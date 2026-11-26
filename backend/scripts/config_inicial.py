"""
Deja la configuración real de BRUTO (lo que confirmó Renzo):

- Take away con 10% de descuento
- Turnos: lunes a sábado de 20:00 a 00:30. Domingo cerrado
- Ticketera apagada (por ahora la cocina usa la pantalla /cocina)
- PedidosYa y Rappi cargadas, apagadas y sin link
- Opción veggie de las hamburguesas prendida y a $0 extra (solo cambia el medallón)
- Cancha 1 a Cancha 12, prendidas

Se puede correr las veces que quieras: no duplica nada, y si algo ya está
como tiene que estar no lo toca. Ojo: si Renzo cambió alguna de estas cosas
desde el panel (ej. le cargó el link a Rappi), correrlo de nuevo lo vuelve a
dejar como está acá. La idea es correrlo una vez, en el deploy.

No toca la pausa, los mensajes, las canchas que agregó Renzo ni los pedidos.

Uso (parado en backend, con el venv activado y la base ya migrada):
    alembic upgrade head
    python -m scripts.config_inicial
"""
from datetime import time
from decimal import Decimal

from sqlalchemy import select

from app.database import SessionLocal
from app.models import AppDelivery, GrupoOpciones, Opcion, Producto, Ubicacion
from app.schemas.config import TurnoIn
from app.services import config as srv

DESCUENTO_TAKEAWAY = 10
# lunes (0) a sábado (5), de 20:00 a 00:30 (pasa la medianoche). Domingo (6) sin turno
TURNOS = [TurnoIn(dia_semana=d, abre=time(20, 0), cierra=time(0, 30)) for d in range(6)]
APPS = ["PedidosYa", "Rappi"]
CANCHAS = [f"Cancha {n}" for n in range(1, 13)]
VEGGIE_GRUPO = "opción veggie"
VEGGIE_OPCION = "medallón veggie"


def _clave(nombre: str) -> str:
    # "Pedidos Ya" y "pedidosya" son la misma app
    return "".join(nombre.lower().split())


def config_general(db) -> list[str]:
    cambios = []
    config = srv.obtener_config(db)
    if config.descuento_takeaway_pct != DESCUENTO_TAKEAWAY:
        cambios.append(f"Descuento take away: de {config.descuento_takeaway_pct}% a {DESCUENTO_TAKEAWAY}%")
        config.descuento_takeaway_pct = DESCUENTO_TAKEAWAY
    if config.usar_ticketera:
        cambios.append("Ticketera: estaba prendida, la apagué")
        config.usar_ticketera = False
    return cambios


def turnos(db) -> list[str]:
    actuales = sorted((t.dia_semana, t.abre, t.cierra) for t in srv.turnos(db))
    nuevos = sorted((t.dia_semana, t.abre, t.cierra) for t in TURNOS)
    if actuales == nuevos:
        return []
    # cambiar_turnos reemplaza la semana entera (y hace commit, como desde el panel)
    srv.cambiar_turnos(db, TURNOS)
    return ["Turnos: lunes a sábado de 20:00 a 00:30, domingo cerrado"]


def apps_delivery(db) -> list[str]:
    cambios = []
    todas = srv.apps_delivery(db)
    for nombre in APPS:
        app = next((a for a in todas if _clave(a.nombre) == _clave(nombre)), None)
        if app is None:
            orden = max((a.orden for a in todas), default=-1) + 1
            app = AppDelivery(nombre=nombre, url="", activa=False, orden=orden)
            db.add(app)
            todas.append(app)
            cambios.append(f"{nombre}: cargada (apagada y sin link)")
            continue
        if app.activa or app.url:
            cambios.append(f"{app.nombre}: apagada y sin link")
            app.activa = False
            app.url = ""
    return cambios


def veggie(db) -> list[str]:
    cambios = []
    opciones = db.scalars(
        select(Opcion)
        .join(Opcion.grupo)
        .join(GrupoOpciones.producto)
        .order_by(Producto.orden, Producto.id)
    ).all()
    veggies = [
        o for o in opciones
        if o.nombre.lower() == VEGGIE_OPCION and o.grupo.nombre.lower() == VEGGIE_GRUPO
    ]
    if not veggies:
        return ["OJO: no encontré la opción veggie. ¿Está cargada la carta? (python -m scripts.seed)"]
    for o in veggies:
        if not o.disponible or o.precio_extra != Decimal(0):
            cambios.append(f"Veggie de {o.grupo.producto.nombre}: prendida a $0 extra")
            o.disponible = True
            o.precio_extra = Decimal(0)
    return cambios


def canchas(db) -> list[str]:
    cambios = []
    todas = srv.ubicaciones(db)
    por_nombre = {u.nombre.lower(): u for u in todas}
    for i, nombre in enumerate(CANCHAS):
        u = por_nombre.get(nombre.lower())
        if u is None:
            u = Ubicacion(nombre=nombre, activa=True, orden=i)
            db.add(u)
            cambios.append(f"{nombre}: cargada")
            continue
        if not u.activa:
            u.activa = True
            cambios.append(f"{u.nombre}: prendida")
        u.orden = i
    # Las que agregó Renzo quedan después de las 12, en el orden que tenían
    otras = [u for u in todas if u.nombre.lower() not in {c.lower() for c in CANCHAS}]
    for j, u in enumerate(otras):
        u.orden = len(CANCHAS) + j
    return cambios


def aplicar(db) -> list[str]:
    """Deja todo como tiene que estar. Devuelve lo que cambió (vacío = ya estaba)."""
    cambios = turnos(db)
    cambios += config_general(db)
    cambios += apps_delivery(db)
    cambios += veggie(db)
    cambios += canchas(db)
    db.commit()
    return cambios


def main():
    with SessionLocal() as db:
        cambios = aplicar(db)
    if not cambios:
        print("Ya estaba todo como tiene que estar. No cambié nada.")
        return
    print("Listo. Lo que cambié:")
    for c in cambios:
        print(f"  - {c}")


if __name__ == "__main__":
    main()
