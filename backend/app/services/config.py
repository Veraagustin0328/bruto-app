"""Horario de la cantina, pausa y demás cosas que Renzo cambia desde el panel."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.config import AppDelivery, Configuracion, Horario, Ubicacion
from app.schemas.config import MAX_APPS_DELIVERY, MAX_UBICACIONES


def ahora_local() -> datetime:
    # Aparte para poder moverla en los tests
    return datetime.now(ZoneInfo(settings.zona_horaria))


def obtener_config(db: Session) -> Configuracion:
    # La fila la crea la migración. Si no está (base nueva), la armo con los valores por defecto
    config = db.get(Configuracion, 1)
    if config is None:
        config = Configuracion(id=1)
        db.add(config)
        db.commit()
        db.refresh(config)
    return config


def horarios(db: Session) -> list[Horario]:
    return list(db.scalars(select(Horario).order_by(Horario.dia_semana)))


def apps_delivery(db: Session, solo_activas: bool = False) -> list[AppDelivery]:
    consulta = select(AppDelivery).order_by(AppDelivery.orden, AppDelivery.id)
    if solo_activas:
        # Prendida y con link: lo que ve el cliente
        consulta = consulta.where(AppDelivery.activa.is_(True), AppDelivery.url != "")
    return list(db.scalars(consulta))


SIN_URL = "Cargale el link (https://) antes de prenderla"


def _app_repetida(db: Session, nombre: str, menos_id: int | None = None) -> bool:
    return any(a.nombre.lower() == nombre.lower() and a.id != menos_id for a in apps_delivery(db))


def crear_app(db: Session, datos) -> AppDelivery:
    todas = apps_delivery(db)
    if len(todas) >= MAX_APPS_DELIVERY:
        raise ConfigInvalida(f"Como mucho {MAX_APPS_DELIVERY} apps de delivery")
    if _app_repetida(db, datos.nombre):
        raise ConfigInvalida(f"Ya hay una app que se llama {datos.nombre}")
    if datos.activa and not datos.url:
        raise ConfigInvalida(SIN_URL)
    app = AppDelivery(
        nombre=datos.nombre, url=datos.url, activa=datos.activa, logo_url=datos.logo_url,
        orden=max((a.orden for a in todas), default=-1) + 1,
    )
    db.add(app)
    db.commit()
    return app


def editar_app(db: Session, app: AppDelivery, cambios) -> AppDelivery:
    campos = cambios.model_fields_set
    nombre = cambios.nombre if "nombre" in campos and cambios.nombre is not None else app.nombre
    url = cambios.url if "url" in campos and cambios.url is not None else app.url
    activa = cambios.activa if "activa" in campos and cambios.activa is not None else app.activa
    if _app_repetida(db, nombre, app.id):
        raise ConfigInvalida(f"Ya hay una app que se llama {nombre}")
    # Si le borran el link a una prendida, no la dejo prendida sin link: aviso
    if activa and not url:
        raise ConfigInvalida(SIN_URL)
    app.nombre, app.url, app.activa = nombre, url, activa
    if "logo_url" in campos:
        app.logo_url = cambios.logo_url
    db.commit()
    return app


def borrar_app(db: Session, app: AppDelivery):
    db.delete(app)
    db.commit()


def ordenar_apps(db: Session, ids: list[int]):
    actuales = {a.id: a for a in apps_delivery(db)}
    if len(ids) != len(set(ids)) or set(ids) != set(actuales):
        raise ConfigInvalida("Mandá todos los ids, sin repetir ni agregar otros")
    for posicion, id_ in enumerate(ids):
        actuales[id_].orden = posicion
    db.commit()


class ConfigInvalida(Exception):
    """Algo de la configuración no cierra (va como 400, con el mensaje para Renzo)."""


# ---------- ubicaciones (las canchas) ----------


def ubicaciones(db: Session, solo_activas: bool = False) -> list[Ubicacion]:
    consulta = select(Ubicacion).order_by(Ubicacion.orden, Ubicacion.id)
    if solo_activas:
        consulta = consulta.where(Ubicacion.activa.is_(True))
    return list(db.scalars(consulta))


def _nombre_repetido(db: Session, nombre: str, menos_id: int | None = None) -> bool:
    return any(u.nombre.lower() == nombre.lower() and u.id != menos_id for u in ubicaciones(db))


def crear_ubicacion(db: Session, nombre: str, activa: bool = True) -> Ubicacion:
    todas = ubicaciones(db)
    if len(todas) >= MAX_UBICACIONES:
        raise ConfigInvalida(f"Como mucho {MAX_UBICACIONES} ubicaciones")
    if _nombre_repetido(db, nombre):
        raise ConfigInvalida(f"Ya hay una ubicación que se llama {nombre}")
    u = Ubicacion(nombre=nombre, activa=activa, orden=max((x.orden for x in todas), default=-1) + 1)
    db.add(u)
    db.commit()
    return u


def editar_ubicacion(db: Session, u: Ubicacion, nombre: str | None, activa: bool | None) -> Ubicacion:
    if nombre is not None:
        if _nombre_repetido(db, nombre, u.id):
            raise ConfigInvalida(f"Ya hay una ubicación que se llama {nombre}")
        u.nombre = nombre
    if activa is not None:
        u.activa = activa
    db.commit()
    return u


def ordenar_ubicaciones(db: Session, ids: list[int]):
    actuales = {u.id: u for u in ubicaciones(db)}
    if len(ids) != len(set(ids)) or set(ids) != set(actuales):
        raise ConfigInvalida("Mandá todos los ids, sin repetir ni agregar otros")
    for posicion, id_ in enumerate(ids):
        actuales[id_].orden = posicion
    db.commit()


# ---------- horario ----------


def _dentro(h: Horario, dia: int, hora: time) -> bool:
    """¿La hora cae en el turno que ARRANCÓ el día `dia`?"""
    if not h.abierto:
        return False
    if h.abre < h.cierra:  # turno normal, ej. 12:00 a 16:00
        return h.abre <= hora < h.cierra
    # Pasa la medianoche: el turno del día es desde que abre hasta las 24
    return hora >= h.abre


def esta_en_horario(db: Session, ahora: datetime | None = None) -> bool:
    lista = horarios(db)
    if not lista:
        # Sin horarios cargados no frenamos la venta (la migración los carga)
        return True

    ahora = (ahora or ahora_local()).astimezone(ZoneInfo(settings.zona_horaria))
    por_dia = {h.dia_semana: h for h in lista}
    hoy = ahora.weekday()
    hora = ahora.time().replace(tzinfo=None)

    h = por_dia.get(hoy)
    if h and _dentro(h, hoy, hora):
        return True

    # Lo que quedó del turno de ayer después de la medianoche (ej. martes 00:15
    # es parte del turno del lunes que cierra 00:30)
    ayer = (ahora - timedelta(days=1)).weekday()
    h = por_dia.get(ayer)
    return bool(h and h.abierto and h.cierra <= h.abre and hora < h.cierra)


def estado_tienda(db: Session, ahora: datetime | None = None) -> dict:
    config = obtener_config(db)
    abierto = esta_en_horario(db, ahora)
    pausado = config.pedidos_pausados

    mensaje = None
    if not abierto:
        mensaje = config.mensaje_cerrado
    elif pausado:
        mensaje = config.mensaje_pausado

    hoy = (ahora or ahora_local()).astimezone(ZoneInfo(settings.zona_horaria)).weekday()
    h = next((x for x in horarios(db) if x.dia_semana == hoy), None)

    return {
        "abierto": abierto,
        "pausado": pausado,
        "acepta_pedidos": abierto and not pausado,
        "mensaje": mensaje,
        "apps_delivery": apps_delivery(db, solo_activas=True),
        "horario_hoy": h if h and h.abierto else None,
        "ubicaciones": ubicaciones(db, solo_activas=True),
    }


def motivo_para_no_aceptar(db: Session) -> str | None:
    # None = se puede pedir. Si no, el mensaje para el cliente
    estado = estado_tienda(db)
    return None if estado["acepta_pedidos"] else estado["mensaje"]
