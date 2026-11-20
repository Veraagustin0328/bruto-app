"""Horario de la cantina, pausa y demás cosas que Renzo cambia desde el panel."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.config import AppDelivery, Configuracion, Horario, Ubicacion
from app.schemas.config import MAX_UBICACIONES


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


def apps_delivery(db: Session) -> list[AppDelivery]:
    return list(db.scalars(select(AppDelivery).order_by(AppDelivery.orden, AppDelivery.id)))


def cambiar_apps_delivery(db: Session, apps: list) -> list[AppDelivery]:
    # Se reemplaza la lista entera (como el horario): lo que Renzo ve al guardar es lo que queda
    for vieja in apps_delivery(db):
        db.delete(vieja)
    db.flush()
    for orden, app in enumerate(apps):
        db.add(AppDelivery(nombre=app.nombre, link=app.link, orden=orden))
    db.commit()
    return apps_delivery(db)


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
        "apps_delivery": apps_delivery(db),
        "horario_hoy": h if h and h.abierto else None,
        "ubicaciones": ubicaciones(db, solo_activas=True),
    }


def motivo_para_no_aceptar(db: Session) -> str | None:
    # None = se puede pedir. Si no, el mensaje para el cliente
    estado = estado_tienda(db)
    return None if estado["acepta_pedidos"] else estado["mensaje"]
