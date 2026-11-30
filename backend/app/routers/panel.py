from datetime import date
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.deps import requiere_rol
from app.models import EstadoPedido, Pedido, Rol, Usuario
from app.routers.tienda import leer_clave
from app.schemas.caja import CajaDia, CajaHistorial
from app.schemas.panel import (
    AjustesPanel,
    CambioEstado,
    ClienteOut,
    PedidoConAviso,
    PedidoPanelOut,
    ReciboWhatsapp,
    ResumenDia,
)
from app.schemas.pedido import PedidoMostrador
from app.services import caja as caja_srv
from app.services import clientes as clientes_srv
from app.services import config as config_srv
from app.services import panel as srv
from app.services import recibo as recibo_srv
from app.services.pedidos import PedidoInvalido, crear_o_repetir
from app.ws import avisar_impresora, avisar_pedido

router = APIRouter(prefix="/api/panel", tags=["Panel de la cantina"])

# Quién entra a qué. El admin pasa siempre (lo resuelve requiere_rol)
cantina = requiere_rol(Rol.cantina)
cantina_o_cocina = requiere_rol(Rol.cantina, Rol.cocina)
solo_admin = requiere_rol(Rol.admin)


def traer_pedido(pedido_id: int, db: Session = Depends(get_db)) -> Pedido:
    pedido = srv.buscar(db, pedido_id)
    if pedido is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No existe ese pedido")
    return pedido


def a_400(e: PedidoInvalido):
    # SinPermiso es un PedidoInvalido pero va como 403
    codigo = status.HTTP_403_FORBIDDEN if isinstance(e, srv.SinPermiso) else status.HTTP_400_BAD_REQUEST
    return HTTPException(status_code=codigo, detail=str(e))


@router.get("/ajustes", response_model=AjustesPanel)
def ajustes(db: Session = Depends(get_db), _: Usuario = Depends(cantina_o_cocina)):
    # Si hay ticketera (para mostrar o no "comanda sin imprimir" y Reimprimir).
    # Configuración entera es solo del admin; esto lo ve también la cantina
    return {"usar_ticketera": config_srv.ticketera_prendida(db), "frontend_url": settings.frontend_url}


@router.get("/pedidos", response_model=list[PedidoPanelOut])
def listar_pedidos(
    estado: list[EstadoPedido] | None = Query(
        default=None,
        description="Filtrar por estado. Sin nada trae los activos (recibido, en preparación y listo)",
    ),
    todos: bool = Query(default=False, description="true = todos los de la jornada, incluidos entregados y cancelados"),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(cantina_o_cocina),
):
    # La cocina nunca ve los de MP sin pagar. La cantina y el admin sí (con ?todos=true)
    sin_pendientes = usuario.rol == Rol.cocina
    if todos:
        return srv.pedidos_de_la_jornada(db, sin_pendientes_de_pago=sin_pendientes)
    return srv.pedidos_de_la_jornada(db, estado or srv.ACTIVOS, sin_pendientes_de_pago=sin_pendientes)


@router.get("/resumen", response_model=ResumenDia)
def resumen_del_dia(db: Session = Depends(get_db), _: Usuario = Depends(cantina)):
    return srv.resumen(db)


@router.get("/caja", response_model=CajaDia)
def caja_del_dia(
    fecha: date | None = Query(default=None, description="AAAA-MM-DD, el día en que arrancó la jornada. Sin fecha, la de hoy"),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(cantina),
):
    # La jornada va de 6 AM a 6 AM. La cantina solo ve la de hoy; el admin, cualquiera
    hoy = caja_srv.hoy()
    fecha = fecha or hoy
    if usuario.rol != Rol.admin and fecha != hoy:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="La cantina solo puede ver la caja de hoy")
    return caja_srv.caja_del_dia(db, fecha)


@router.get("/caja/historial", response_model=CajaHistorial)
def historial_de_caja(
    desde: date | None = Query(default=None, description="AAAA-MM-DD. Sin nada, 30 días antes de hasta"),
    hasta: date | None = Query(default=None, description="AAAA-MM-DD. Sin nada, hoy"),
    db: Session = Depends(get_db),
    _: Usuario = Depends(solo_admin),
):
    # Total por día, para ver cómo viene el mes (solo Renzo)
    try:
        return caja_srv.historial(db, desde, hasta)
    except caja_srv.RangoInvalido as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


OrdenClientes = Literal["total", "pedidos", "ultimo", "nombre"]


@router.get("/clientes", response_model=list[ClienteOut])
def lista_de_clientes(
    buscar: str = Query(default="", max_length=60, description="Nombre o teléfono (sin importar tildes)"),
    orden: OrdenClientes = Query(default="total", description="total (lo que más gastaron), pedidos, ultimo o nombre"),
    db: Session = Depends(get_db),
    _: Usuario = Depends(solo_admin),
):
    # Los clientes con algún pedido pagado (la base para los puntos). Solo Renzo
    return clientes_srv.lista(db, buscar, orden)


@router.get("/clientes/csv", response_class=Response)
def clientes_en_csv(
    buscar: str = Query(default="", max_length=60),
    orden: OrdenClientes = Query(default="total"),
    db: Session = Depends(get_db),
    _: Usuario = Depends(solo_admin),
):
    # Lo mismo que la lista (con el mismo filtro y orden), para abrir en Excel
    texto = clientes_srv.a_csv(clientes_srv.lista(db, buscar, orden))
    nombre = f"clientes-bruto-{caja_srv.hoy().isoformat()}.csv"
    return Response(
        content=texto.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
    )


@router.post(
    "/mostrador",
    response_model=PedidoPanelOut,
    status_code=status.HTTP_201_CREATED,
    responses={200: {"description": "Ese Idempotency-Key ya se usó: devuelve el pedido que ya existía"}},
)
def venta_mostrador(
    datos: PedidoMostrador,
    response: Response,
    avisos: BackgroundTasks,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(cantina),
    idempotency_key: str | None = Header(
        default=None,
        alias="Idempotency-Key",
        description="Uno por ticket. Si el wifi de la caja falla y se reintenta, no se carga dos veces",
    ),
):
    # Venta en la caja: entra cobrado y en recibido, a la cocina y a la ticketera.
    # Sin los límites de la tienda (lo carga alguien logueado) y sin mirar horario
    # ni pausa: si hay alguien parado en la caja, la cantina decide. El precio lo
    # calcula el backend igual que en la tienda
    clave = leer_clave(idempotency_key)
    try:
        # El usuario queda anotado si hace un descuento
        pedido, es_nuevo = crear_o_repetir(db, datos, clave, usuario)
    except PedidoInvalido as e:
        raise a_400(e)

    if not es_nuevo:
        response.status_code = status.HTTP_200_OK
        return srv.buscar(db, pedido.id)

    avisos.add_task(avisar_pedido, pedido.id, "pedido_nuevo")
    return srv.buscar(db, pedido.id)


@router.get("/pedidos/{pedido_id}", response_model=PedidoPanelOut)
def ver_pedido(pedido: Pedido = Depends(traer_pedido), _: Usuario = Depends(cantina_o_cocina)):
    return pedido


@router.get("/pedidos/{pedido_id}/recibo-whatsapp", response_model=ReciboWhatsapp)
def recibo_whatsapp(pedido: Pedido = Depends(traer_pedido), _: Usuario = Depends(cantina)):
    # El texto del recibo y el wa.me con el chat del cliente. No cambia nada:
    # que se tocó el botón lo anota POST .../recibo-enviado
    try:
        return recibo_srv.recibo_whatsapp(pedido)
    except PedidoInvalido as e:
        raise a_400(e)


@router.post("/pedidos/{pedido_id}/recibo-enviado", response_model=PedidoPanelOut)
def recibo_enviado(
    avisos: BackgroundTasks,
    pedido: Pedido = Depends(traer_pedido),
    db: Session = Depends(get_db),
    _: Usuario = Depends(cantina),
):
    # El panel lo llama cuando se toca "Mandar recibo" (o "Reenviar"), así la
    # otra compu de la cantina también ve la tilde
    try:
        recibo_srv.marcar_enviado(db, pedido)
    except PedidoInvalido as e:
        raise a_400(e)
    avisos.add_task(avisar_pedido, pedido.id, "pedido_actualizado")
    return srv.buscar(db, pedido.id)


@router.patch("/pedidos/{pedido_id}/estado", response_model=PedidoConAviso)
def cambiar_estado(
    cambio: CambioEstado,
    avisos: BackgroundTasks,
    pedido: Pedido = Depends(traer_pedido),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(cantina_o_cocina),
):
    aviso = srv.aviso_al_cancelar(pedido) if cambio.estado == EstadoPedido.cancelado else None
    try:
        actualizado = srv.cambiar_estado(db, pedido, cambio.estado, usuario)
    except PedidoInvalido as e:
        raise a_400(e)
    # La cocina marca "listo" y la cantina y el celu del cliente lo ven al toque
    avisos.add_task(avisar_pedido, actualizado.id, "pedido_actualizado")

    respuesta = PedidoConAviso.model_validate(actualizado)
    if actualizado.estado == EstadoPedido.cancelado:
        respuesta.aviso = aviso
    return respuesta


@router.post("/pedidos/{pedido_id}/cobrar", response_model=PedidoPanelOut)
def cobrar(
    avisos: BackgroundTasks,
    pedido: Pedido = Depends(traer_pedido),
    db: Session = Depends(get_db),
    _: Usuario = Depends(cantina),
):
    # Marca como cobrado un pedido en efectivo
    try:
        actualizado = srv.cobrar_efectivo(db, pedido)
    except PedidoInvalido as e:
        raise a_400(e)
    avisos.add_task(avisar_pedido, actualizado.id, "pedido_actualizado")
    return actualizado


@router.post("/pedidos/{pedido_id}/cobrar-y-entregar", response_model=PedidoPanelOut)
def cobrar_y_entregar(
    avisos: BackgroundTasks,
    pedido: Pedido = Depends(traer_pedido),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(cantina),
):
    # Lo que usa el chico de la cantina al dar un pedido en efectivo: cobra y entrega
    try:
        actualizado = srv.cobrar_y_entregar(db, pedido, usuario)
    except PedidoInvalido as e:
        raise a_400(e)
    avisos.add_task(avisar_pedido, actualizado.id, "pedido_actualizado")
    return actualizado


@router.post("/pedidos/{pedido_id}/reimprimir", response_model=PedidoPanelOut)
def reimprimir(
    avisos: BackgroundTasks,
    pedido: Pedido = Depends(traer_pedido),
    db: Session = Depends(get_db),
    _: Usuario = Depends(cantina),
):
    try:
        actualizado = srv.pedir_reimpresion(db, pedido)
    except PedidoInvalido as e:
        raise a_400(e)
    avisos.add_task(avisar_pedido, actualizado.id, "pedido_actualizado")
    # Al agente de la ticketera le llega al toque, sin esperar a que consulte
    avisos.add_task(avisar_impresora, actualizado.id)
    return actualizado
