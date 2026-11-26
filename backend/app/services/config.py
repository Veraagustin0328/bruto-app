"""Horario de la cantina, pausa y demás cosas que Renzo cambia desde el panel."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.config import AppDelivery, Configuracion, Turno, Ubicacion
from app.schemas.config import DIAS, MAX_APPS_DELIVERY, MAX_UBICACIONES, hhmm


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


def ticketera_prendida(db: Session) -> bool:
    return obtener_config(db).usar_ticketera


def turnos(db: Session) -> list[Turno]:
    return list(db.scalars(select(Turno).order_by(Turno.dia_semana, Turno.abre)))


def cambiar_turnos(db: Session, nuevos: list) -> list[Turno]:
    # Se reemplaza la semana entera: lo que Renzo ve al guardar es lo que queda
    for viejo in turnos(db):
        db.delete(viejo)
    db.flush()
    for t in nuevos:
        db.add(Turno(dia_semana=t.dia_semana, abre=t.abre, cierra=t.cierra))
    db.commit()
    return turnos(db)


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


# ---------- horario por turnos ----------


def cruza(t: Turno) -> bool:
    # Pasa la medianoche (20:00 a 00:30)
    return t.cierra <= t.abre


def _local(ahora: datetime | None) -> datetime:
    return (ahora or ahora_local()).astimezone(ZoneInfo(settings.zona_horaria))


def turno_abierto(lista: list[Turno], ahora: datetime) -> tuple[Turno, datetime] | None:
    """El turno que está abierto ahora y a qué hora cierra, o None."""
    hoy = ahora.weekday()
    ayer = (hoy - 1) % 7
    hora = ahora.time().replace(tzinfo=None)
    for t in lista:
        # Un turno de hoy
        if t.dia_semana == hoy and (t.abre <= hora < t.cierra or (cruza(t) and hora >= t.abre)):
            dia_cierre = ahora.date() + timedelta(days=1 if cruza(t) else 0)
            return t, datetime.combine(dia_cierre, t.cierra, tzinfo=ahora.tzinfo)
        # Lo que queda del de ayer después de la medianoche (martes 00:15 es del lunes hasta las 00:30)
        if t.dia_semana == ayer and cruza(t) and hora < t.cierra:
            return t, datetime.combine(ahora.date(), t.cierra, tzinfo=ahora.tzinfo)
    return None


def esta_en_horario(db: Session, ahora: datetime | None = None) -> bool:
    lista = turnos(db)
    if not lista:
        # Sin ningún turno cargado no frenamos la venta (como antes con los horarios)
        return True
    return turno_abierto(lista, _local(ahora)) is not None


def proxima_apertura(lista: list[Turno], ahora: datetime) -> dict | None:
    """Cuándo abre la próxima vez: {"cuando": "hoy" | "mañana" | "el jueves", "hora", "dia_semana"}."""
    for dias in range(8):
        fecha = ahora.date() + timedelta(days=dias)
        del_dia = sorted((t for t in lista if t.dia_semana == fecha.weekday()), key=lambda t: t.abre)
        for t in del_dia:
            if datetime.combine(fecha, t.abre, tzinfo=ahora.tzinfo) > ahora:
                cuando = "hoy" if dias == 0 else "mañana" if dias == 1 else f"el {DIAS[fecha.weekday()]}"
                return {"cuando": cuando, "hora": t.abre, "dia_semana": t.dia_semana}
    return None


def estado_tienda(db: Session, ahora: datetime | None = None) -> dict:
    config = obtener_config(db)
    ahora = _local(ahora)
    lista = turnos(db)
    abierto_ahora = turno_abierto(lista, ahora) if lista else None
    abierto = abierto_ahora is not None or not lista
    pausado = config.pedidos_pausados
    proxima = None if abierto else proxima_apertura(lista, ahora)

    mensaje = None
    if not abierto:
        if proxima:
            mensaje = f"Ahora estamos cerrados. Abrimos {proxima['cuando']} a las {hhmm(proxima['hora'])}"
        else:
            mensaje = config.mensaje_cerrado
    elif pausado:
        # La pausa pisa el horario, como siempre
        mensaje = config.mensaje_pausado

    return {
        "abierto": abierto,
        "pausado": pausado,
        "acepta_pedidos": abierto and not pausado,
        "mensaje": mensaje,
        "apps_delivery": apps_delivery(db, solo_activas=True),
        "cierra_a": abierto_ahora[1].time() if abierto_ahora else None,
        "turnos_hoy": [t for t in lista if t.dia_semana == ahora.weekday()],
        "proxima_apertura": proxima,
        "ubicaciones": ubicaciones(db, solo_activas=True),
        "descuento_takeaway_pct": config.descuento_takeaway_pct,
    }


def motivo_para_no_aceptar(db: Session) -> str | None:
    # None = se puede pedir. Si no, el mensaje para el cliente
    estado = estado_tienda(db)
    return None if estado["acepta_pedidos"] else estado["mensaje"]
