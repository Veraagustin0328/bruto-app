from collections import defaultdict
from datetime import datetime, time, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.models import (
    EstadoPago,
    EstadoPedido,
    GrupoOpciones,
    MetodoPago,
    ModoPedido,
    Opcion,
    OrigenDescuento,
    Pedido,
    PedidoItem,
    PedidoItemOpcion,
    Producto,
    TipoDescuento,
    TipoGrupo,
    Ubicacion,
    Usuario,
)
from app.models.pedido import ALFABETO_CORTO, LARGO_CORTO
from app.schemas.pedido import ItemNuevo, PedidoMostrador, PedidoNuevo
from app.services import clientes
from app.services.config import obtener_config


class PedidoInvalido(Exception):
    """Algo del pedido no cierra (producto apagado, opción que no va, etc.).
    El mensaje es para mostrárselo al cliente tal cual."""


# ---------- numeración del día ----------


def inicio_jornada(ahora: datetime | None = None) -> datetime:
    # La jornada va de las 6 de la mañana a las 6 del día siguiente
    zona = ZoneInfo(settings.zona_horaria)
    ahora = (ahora or datetime.now(zona)).astimezone(zona)
    corte = datetime.combine(ahora.date(), time(settings.hora_corte_jornada), tzinfo=zona)
    if ahora < corte:
        corte -= timedelta(days=1)
    # Lo devuelvo en UTC: en Postgres da igual, pero SQLite (los tests)
    # compara las fechas como texto y sin esto se corre 3 horas
    return corte.astimezone(timezone.utc)


def siguiente_numero(db: Session) -> int:
    # Si entran dos pedidos en el mismo segundo, este lock hace que uno espere
    # al otro y no salgan los dos con el mismo número. Se suelta solo al commitear
    if db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(4242)"))

    ultimo = db.scalar(
        select(func.max(Pedido.numero)).where(Pedido.created_at >= inicio_jornada())
    )
    return (ultimo or 0) + 1


# ---------- armado y precio de cada item ----------


def armar_item(producto: Producto, item: ItemNuevo) -> PedidoItem:
    if not producto.visible or not producto.disponible:
        raise PedidoInvalido(f"{producto.nombre} no está disponible ahora")

    # Todas las opciones que puede tener este producto, por id
    opciones_validas: dict[int, Opcion] = {
        op.id: op for grupo in producto.grupos for op in grupo.opciones
    }

    elegidas_por_grupo: dict[int, list[tuple[Opcion, int]]] = defaultdict(list)
    ya_vistas = set()

    for elegida in item.opciones:
        opcion = opciones_validas.get(elegida.opcion_id)
        if opcion is None:
            raise PedidoInvalido(f"Hay una opción que no corresponde a {producto.nombre}")
        if opcion.id in ya_vistas:
            raise PedidoInvalido(f"La opción {opcion.nombre} está repetida")
        if not opcion.disponible:
            raise PedidoInvalido(f"{opcion.nombre} no está disponible ahora")
        if opcion.cantidad_max is not None and elegida.cantidad > opcion.cantidad_max:
            veces = "una vez" if opcion.cantidad_max == 1 else f"{opcion.cantidad_max} veces"
            raise PedidoInvalido(f"{opcion.nombre} se puede pedir {veces}")
        ya_vistas.add(opcion.id)
        elegidas_por_grupo[opcion.grupo_id].append((opcion, elegida.cantidad))

    # Reglas de cada grupo: obligatorio, única, tope de selecciones
    for grupo in producto.grupos:
        elegidas = elegidas_por_grupo.get(grupo.id, [])

        if grupo.obligatorio and not elegidas:
            raise PedidoInvalido(f"Elegí {grupo.nombre.lower()} para {producto.nombre}")

        if grupo.tipo == TipoGrupo.unica and (
            len(elegidas) > 1 or any(cant > 1 for _, cant in elegidas)
        ):
            raise PedidoInvalido(f"En {grupo.nombre.lower()} se elige una sola opción")

        if grupo.max_selecciones is not None and len(elegidas) > grupo.max_selecciones:
            raise PedidoInvalido(
                f"En {grupo.nombre.lower()} podés elegir hasta {grupo.max_selecciones}"
            )

    # El precio lo calculamos acá, nunca confiamos en lo que manda el celu
    precio_unitario = Decimal(producto.precio)
    opciones_item = []

    for grupo in producto.grupos:
        for opcion, cantidad in elegidas_por_grupo.get(grupo.id, []):
            precio_unitario += Decimal(opcion.precio_extra) * cantidad
            opciones_item.append(
                PedidoItemOpcion(
                    nombre_grupo=grupo.nombre,
                    nombre_opcion=opcion.nombre,
                    precio_extra=opcion.precio_extra,
                    cantidad=cantidad,
                )
            )

    return PedidoItem(
        producto_id=producto.id,
        nombre_producto=producto.nombre,
        precio_unitario=precio_unitario,
        cantidad=item.cantidad,
        nota=item.nota,
        opciones=opciones_item,
    )


# ---------- crear el pedido ----------


def buscar_por_clave(db: Session, clave: str) -> Pedido | None:
    return db.scalar(
        select(Pedido)
        .where(Pedido.clave_idempotencia == clave)
        .options(selectinload(Pedido.items).selectinload(PedidoItem.opciones))
    )


def armar_items(db: Session, items_pedidos: list[ItemNuevo]) -> tuple[list[PedidoItem], Decimal]:
    """Los items con su precio calculado acá y el total. Lo usan la tienda y el mostrador."""
    ids = {item.producto_id for item in items_pedidos}
    productos = {
        p.id: p
        for p in db.scalars(
            select(Producto)
            .where(Producto.id.in_(ids))
            .options(selectinload(Producto.grupos).selectinload(GrupoOpciones.opciones))
        )
    }

    faltantes = ids - productos.keys()
    if faltantes:
        raise PedidoInvalido("Hay un producto en tu pedido que ya no está en la carta")

    items = [armar_item(productos[item.producto_id], item) for item in items_pedidos]
    total = sum((it.precio_unitario * it.cantidad for it in items), Decimal(0))
    return items, total


# ---------- descuentos ----------


def a_pesos(valor) -> Decimal:
    # Los montos van redondeados a pesos enteros
    return Decimal(valor).quantize(Decimal(1), rounding=ROUND_HALF_UP)


def calcular_descuento(subtotal: Decimal, tipo: TipoDescuento, valor: Decimal) -> tuple[Decimal, Decimal]:
    """(valor guardado, pesos que se descuentan). Tira PedidoInvalido si no va."""
    if tipo == TipoDescuento.porcentaje:
        if not 0 <= valor <= 100:
            raise PedidoInvalido("El porcentaje va de 0 a 100")
        return Decimal(valor), a_pesos(Decimal(subtotal) * Decimal(valor) / 100)
    valor = a_pesos(valor)
    if valor > subtotal:
        raise PedidoInvalido("El descuento no puede ser más que el subtotal")
    return valor, valor


def aplicar_descuento(pedido: Pedido, tipo, valor, origen, motivo=None, usuario: Usuario | None = None):
    """Completa los campos del descuento y el total. Valor 0 = sin descuento."""
    pedido.descuento_monto = Decimal(0)
    pedido.total = pedido.subtotal
    if tipo is None or not valor:
        return
    guardado, monto = calcular_descuento(pedido.subtotal, tipo, Decimal(valor))
    if monto <= 0:
        return
    pedido.descuento_tipo = tipo
    pedido.descuento_valor = guardado
    pedido.descuento_monto = monto
    pedido.descuento_origen = origen
    pedido.descuento_motivo = motivo
    pedido.descuento_usuario_id = usuario.id if usuario else None
    pedido.total = Decimal(pedido.subtotal) - monto


def nombre_ubicacion(db: Session, ubicacion_id: int | None) -> str | None:
    # Comer acá: la ubicación tiene que existir y estar prendida. Se guarda el
    # nombre copiado (como los productos), así si Renzo la renombra el pedido queda igual
    if ubicacion_id is None:
        return None
    u = db.get(Ubicacion, ubicacion_id)
    if u is None or not u.activa:
        raise PedidoInvalido("Esa ubicación ya no está disponible. Elegí otra")
    return u.nombre


def crear_pedido(db: Session, datos: PedidoNuevo, clave: str | None = None) -> Pedido:
    """Arma y guarda el pedido. Si viene `clave` (el Idempotency-Key del celu)
    y dos pedidos con la misma llegan a la vez, el segundo choca con la columna
    única: ahí devuelvo el primero en vez de explotar (ver crear_o_repetir)."""
    items, total = armar_items(db, datos.items)
    ubicacion = nombre_ubicacion(db, datos.ubicacion_id)
    # El % de take away de ahora (sobre el subtotal con extras), efectivo o MP
    pct = obtener_config(db).descuento_takeaway_pct if datos.modo == ModoPedido.take_away else 0

    # Efectivo: entra directo a la cantina y se cobra al entregar.
    # Mercado Pago: queda esperando hasta que MP confirme el pago (webhook)
    if datos.metodo_pago == MetodoPago.efectivo:
        estado = EstadoPedido.recibido
    else:
        estado = EstadoPedido.pendiente_pago

    pedido = Pedido(
        numero=siguiente_numero(db),
        modo=datos.modo,
        ubicacion=ubicacion,
        nombre=datos.nombre,
        apellido=datos.apellido,
        telefono=datos.telefono,
        notas=(datos.notas or "").strip() or None,
        metodo_pago=datos.metodo_pago,
        estado=estado,
        subtotal=total,
        total=total,
        items=items,
        clave_idempotencia=clave,
    )
    if pct:
        aplicar_descuento(pedido, TipoDescuento.porcentaje, pct, OrigenDescuento.takeaway)

    db.add(pedido)
    db.commit()
    db.refresh(pedido)
    return pedido


def crear_pedido_mostrador(
    db: Session, datos: PedidoMostrador, clave: str | None = None, usuario: Usuario | None = None,
) -> Pedido:
    """Venta en la caja: entra ya cobrado y en recibido, directo a la cocina y a la
    ticketera, con su número del día como cualquier otro. Puede llevar un
    descuento a mano ($ o %), que queda anotado con quién lo hizo."""
    items, total = armar_items(db, datos.items)

    pedido = Pedido(
        numero=siguiente_numero(db),
        modo=ModoPedido.mostrador,
        ubicacion=None,
        # Sin apellido: en el mostrador el cliente está ahí parado. El teléfono es
        # opcional, para mandarle el recibo por WhatsApp ("" = no lo dio)
        nombre=datos.nombre or "",
        apellido="",
        telefono=datos.telefono or "",
        notas=None,
        metodo_pago=datos.metodo_pago,
        estado_pago=EstadoPago.aprobado,
        estado=EstadoPedido.recibido,
        subtotal=total,
        total=total,
        items=items,
        clave_idempotencia=clave,
    )
    d = datos.descuento
    if d is not None:
        aplicar_descuento(pedido, d.tipo, d.valor, OrigenDescuento.mostrador, d.motivo, usuario)

    db.add(pedido)
    # Entra ya cobrado: si dejó el teléfono, suma a su historial como cualquier pedido pagado
    clientes.actualizar(db, pedido.telefono)
    db.commit()
    db.refresh(pedido)
    return pedido


def crear_o_repetir(
    db: Session, datos: PedidoNuevo | PedidoMostrador, clave: str | None, usuario: Usuario | None = None,
) -> tuple[Pedido, bool]:
    """Devuelve (pedido, es_nuevo). Si la clave ya se usó, el pedido que ya estaba."""
    if clave:
        existente = buscar_por_clave(db, clave)
        if existente is not None:
            return existente, False
    try:
        if isinstance(datos, PedidoMostrador):
            return crear_pedido_mostrador(db, datos, clave, usuario), True
        return crear_pedido(db, datos, clave), True
    except IntegrityError:
        # Dos reintentos llegaron casi juntos y el otro ganó: devuelvo ese
        db.rollback()
        existente = buscar_por_clave(db, clave) if clave else None
        if existente is None:
            raise
        return existente, False


def activos_del_telefono(db: Session, telefono: str) -> int:
    # Pedidos en curso (los que ve la cocina) de este teléfono
    en_curso = [EstadoPedido.recibido, EstadoPedido.en_preparacion, EstadoPedido.listo]
    return db.scalar(
        select(func.count(Pedido.id)).where(Pedido.telefono == telefono, Pedido.estado.in_(en_curso))
    )


def buscar_por_codigo_corto(db: Session, codigo_corto: str) -> Pedido | None:
    # Si no tiene la pinta de un código corto, ni consulto la base
    if len(codigo_corto) != LARGO_CORTO or any(c not in ALFABETO_CORTO for c in codigo_corto):
        return None
    return db.scalar(
        select(Pedido)
        .where(Pedido.codigo_corto == codigo_corto)
        .options(selectinload(Pedido.items).selectinload(PedidoItem.opciones))
    )


def buscar_por_codigo(db: Session, codigo: str) -> Pedido | None:
    return db.scalar(
        select(Pedido)
        .where(Pedido.codigo == codigo)
        .options(selectinload(Pedido.items).selectinload(PedidoItem.opciones))
    )
