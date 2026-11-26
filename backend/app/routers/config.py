"""Configuración de la cantina: horario por turnos, pausa, mensajes, apps de delivery y ubicaciones.

Todo solo admin, salvo pausar y despausar los pedidos, que también lo hace la
cantina (si a la noche Renzo no está y la cocina explota, lo tienen que poder frenar).
Cada cambio le avisa "config_actualizada" a los paneles abiertos.
"""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import requiere_rol
from app.models import AppDelivery, Rol, Ubicacion, Usuario
from app.schemas.config import (
    AppDeliveryCambios,
    AppDeliveryNueva,
    OrdenApps,
    ConfigCambios,
    ConfigOut,
    OrdenUbicaciones,
    PausaIn,
    PausaOut,
    TurnosIn,
    UbicacionCambios,
    UbicacionNueva,
)
from app.services import config as srv
from app.services import panel as panel_srv
from app.ws import avisar_config

router = APIRouter(prefix="/api/config", tags=["Configuración"])

solo_admin = requiere_rol(Rol.admin)
admin_o_cantina = requiere_rol(Rol.cantina)


def armar(db: Session) -> ConfigOut:
    config = srv.obtener_config(db)
    salida = ConfigOut.model_validate(config)
    salida.turnos = srv.turnos(db)
    salida.apps_delivery = srv.apps_delivery(db)
    salida.ubicaciones = srv.ubicaciones(db)
    return salida


def a_400(e: srv.ConfigInvalida) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("", response_model=ConfigOut)
def ver_config(db: Session = Depends(get_db), _: Usuario = Depends(solo_admin)):
    return armar(db)


@router.patch("", response_model=ConfigOut)
def editar_config(
    cambios: ConfigCambios, avisos: BackgroundTasks,
    db: Session = Depends(get_db), _: Usuario = Depends(solo_admin),
):
    config = srv.obtener_config(db)
    prende_ticketera = cambios.usar_ticketera is True and not config.usar_ticketera
    for campo in cambios.model_fields_set:
        valor = getattr(cambios, campo)
        if valor is None:  # null = no tocar
            continue
        setattr(config, campo, valor.strip() if isinstance(valor, str) else valor)
    if prende_ticketera:
        # Lo que ya está en la cocina se vio en la pantalla: no quiero que salgan
        # todas las comandas viejas de golpe. Si falta alguna, está Reimprimir
        panel_srv.dar_por_impresos(db)
    db.commit()
    avisos.add_task(avisar_config)
    return armar(db)


@router.put("/turnos", response_model=ConfigOut)
def cambiar_turnos(
    datos: TurnosIn, avisos: BackgroundTasks,
    db: Session = Depends(get_db), _: Usuario = Depends(solo_admin),
):
    # Todos los turnos de la semana de una (ya validados: que no se pisen y que
    # ninguno termine después de las 6 del día siguiente)
    srv.cambiar_turnos(db, datos.turnos)
    avisos.add_task(avisar_config)
    return armar(db)


# ---------- apps de delivery: solo admin ----------
# Una por una, como los productos: alta, edición (con prender/apagar), baja y orden


def traer_app(app_id: int, db: Session = Depends(get_db)) -> AppDelivery:
    app = db.get(AppDelivery, app_id)
    if app is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No existe esa app")
    return app


@router.post("/delivery", response_model=ConfigOut, status_code=status.HTTP_201_CREATED)
def crear_app(
    datos: AppDeliveryNueva, avisos: BackgroundTasks,
    db: Session = Depends(get_db), _: Usuario = Depends(solo_admin),
):
    try:
        srv.crear_app(db, datos)
    except srv.ConfigInvalida as e:
        raise a_400(e)
    avisos.add_task(avisar_config)
    return armar(db)


@router.put("/delivery/orden", response_model=ConfigOut)
def ordenar_apps(
    datos: OrdenApps, avisos: BackgroundTasks,
    db: Session = Depends(get_db), _: Usuario = Depends(solo_admin),
):
    try:
        srv.ordenar_apps(db, datos.ids)
    except srv.ConfigInvalida as e:
        raise a_400(e)
    avisos.add_task(avisar_config)
    return armar(db)


@router.patch("/delivery/{app_id}", response_model=ConfigOut)
def editar_app(
    cambios: AppDeliveryCambios, avisos: BackgroundTasks,
    app: AppDelivery = Depends(traer_app),
    db: Session = Depends(get_db), _: Usuario = Depends(solo_admin),
):
    try:
        srv.editar_app(db, app, cambios)
    except srv.ConfigInvalida as e:
        raise a_400(e)
    avisos.add_task(avisar_config)
    return armar(db)


@router.delete("/delivery/{app_id}", response_model=ConfigOut)
def borrar_app(
    avisos: BackgroundTasks,
    app: AppDelivery = Depends(traer_app),
    db: Session = Depends(get_db), _: Usuario = Depends(solo_admin),
):
    srv.borrar_app(db, app)
    avisos.add_task(avisar_config)
    return armar(db)


# ---------- ubicaciones (las canchas): solo admin ----------
# No hay "borrar": se apagan. Así un pedido viejo nunca queda apuntando a algo que no existe


@router.post("/ubicaciones", response_model=ConfigOut, status_code=status.HTTP_201_CREATED)
def crear_ubicacion(
    datos: UbicacionNueva, avisos: BackgroundTasks,
    db: Session = Depends(get_db), _: Usuario = Depends(solo_admin),
):
    try:
        srv.crear_ubicacion(db, datos.nombre, datos.activa)
    except srv.ConfigInvalida as e:
        raise a_400(e)
    avisos.add_task(avisar_config)
    return armar(db)


@router.put("/ubicaciones/orden", response_model=ConfigOut)
def ordenar_ubicaciones(
    datos: OrdenUbicaciones, avisos: BackgroundTasks,
    db: Session = Depends(get_db), _: Usuario = Depends(solo_admin),
):
    try:
        srv.ordenar_ubicaciones(db, datos.ids)
    except srv.ConfigInvalida as e:
        raise a_400(e)
    avisos.add_task(avisar_config)
    return armar(db)


@router.patch("/ubicaciones/{ubicacion_id}", response_model=ConfigOut)
def editar_ubicacion(
    ubicacion_id: int, cambios: UbicacionCambios, avisos: BackgroundTasks,
    db: Session = Depends(get_db), _: Usuario = Depends(solo_admin),
):
    # Renombrar y prender/apagar
    u = db.get(Ubicacion, ubicacion_id)
    if u is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No existe esa ubicación")
    try:
        srv.editar_ubicacion(db, u, cambios.nombre, cambios.activa)
    except srv.ConfigInvalida as e:
        raise a_400(e)
    avisos.add_task(avisar_config)
    return armar(db)


# ---------- pausa: admin y cantina ----------


@router.get("/pausa", response_model=PausaOut)
def ver_pausa(db: Session = Depends(get_db), _: Usuario = Depends(admin_o_cantina)):
    return srv.obtener_config(db)


@router.put("/pausa", response_model=PausaOut)
def pausar(
    datos: PausaIn, avisos: BackgroundTasks,
    db: Session = Depends(get_db), _: Usuario = Depends(admin_o_cantina),
):
    # Se manda el valor (no un "toggle"): si dos celus tocan a la vez no queda al revés
    config = srv.obtener_config(db)
    config.pedidos_pausados = datos.pausado
    db.commit()
    avisos.add_task(avisar_config)
    return config
