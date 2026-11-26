"""Tarea 5 · 3: scripts/config_inicial.py deja la config real de Renzo y se puede correr dos veces."""
from datetime import datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.models import AppDelivery, Opcion, Rol, Turno, Ubicacion
from app.services import config as srv
from scripts import config_inicial
from tests.conftest import crear_usuario, datos_pedido, headers, opcion, producto

MZA = ZoneInfo("America/Argentina/Mendoza")


def veggies(db):
    return [o for o in db.scalars(select(Opcion)) if o.nombre == "Medallón veggie"]


def test_deja_todo_como_dijo_renzo(db, carta):
    cambios = config_inicial.aplicar(db)
    assert cambios  # arrancaba distinto

    config = srv.obtener_config(db)
    assert config.descuento_takeaway_pct == 10
    assert config.usar_ticketera is False

    turnos = db.scalars(select(Turno).order_by(Turno.dia_semana)).all()
    assert [(t.dia_semana, t.abre, t.cierra) for t in turnos] == [(d, time(20), time(0, 30)) for d in range(6)]

    apps = {a.nombre: a for a in db.scalars(select(AppDelivery))}
    assert set(apps) == {"PedidosYa", "Rappi"}
    assert all(not a.activa and a.url == "" for a in apps.values())

    vs = veggies(db)
    assert vs and all(o.disponible and o.precio_extra == 0 for o in vs)

    canchas = srv.ubicaciones(db)
    assert [u.nombre for u in canchas] == [f"Cancha {n}" for n in range(1, 13)]
    assert all(u.activa for u in canchas)


def test_dos_veces_no_duplica_ni_cambia_nada(db, carta):
    config_inicial.aplicar(db)
    antes = (
        len(db.scalars(select(AppDelivery)).all()),
        len(db.scalars(select(Turno)).all()),
        len(db.scalars(select(Ubicacion)).all()),
    )
    assert config_inicial.aplicar(db) == []
    despues = (
        len(db.scalars(select(AppDelivery)).all()),
        len(db.scalars(select(Turno)).all()),
        len(db.scalars(select(Ubicacion)).all()),
    )
    assert antes == despues == (2, 6, 12)


def test_no_duplica_apps_que_ya_estaban(db, carta):
    # La migración ya las carga; con otro nombre parecido tampoco duplica
    db.add_all([
        AppDelivery(nombre="Pedidos Ya", url="https://pedidosya.com/bruto", activa=True, orden=0),
        AppDelivery(nombre="rappi", url="", activa=False, orden=1),
        AppDelivery(nombre="Uber Eats", url="https://ubereats.com/bruto", activa=True, orden=2),
    ])
    db.commit()
    config_inicial.aplicar(db)
    apps = {a.nombre: a for a in db.scalars(select(AppDelivery))}
    assert set(apps) == {"Pedidos Ya", "rappi", "Uber Eats"}
    assert not apps["Pedidos Ya"].activa and apps["Pedidos Ya"].url == ""
    # La que no es de Renzo no se toca
    assert apps["Uber Eats"].activa and apps["Uber Eats"].url


def test_prende_canchas_apagadas_y_respeta_las_que_agrego_renzo(db, carta):
    c5 = db.scalar(select(Ubicacion).where(Ubicacion.nombre == "Cancha 5"))
    c5.activa = False
    db.add(Ubicacion(nombre="Quincho", activa=True, orden=-1))
    db.commit()
    cambios = config_inicial.aplicar(db)
    assert "Cancha 5: prendida" in cambios
    nombres = [u.nombre for u in srv.ubicaciones(db)]
    assert nombres == [f"Cancha {n}" for n in range(1, 13)] + ["Quincho"]
    assert len(nombres) == 13


def test_carga_las_canchas_si_no_estan(db, carta):
    for u in db.scalars(select(Ubicacion)):
        db.delete(u)
    db.commit()
    config_inicial.aplicar(db)
    assert [u.nombre for u in srv.ubicaciones(db, solo_activas=True)] == [f"Cancha {n}" for n in range(1, 13)]


def test_apaga_la_ticketera(db, carta, con_ticketera):
    assert "Ticketera: estaba prendida, la apagué" in config_inicial.aplicar(db)
    assert srv.obtener_config(db).usar_ticketera is False


def test_sin_carta_avisa_y_no_explota(db):
    cambios = config_inicial.aplicar(db)
    assert any(c.startswith("OJO") for c in cambios)
    assert srv.obtener_config(db).descuento_takeaway_pct == 10


def test_la_veggie_sale_al_mismo_precio(client, db, carta):
    config_inicial.aplicar(db)
    srv.cambiar_turnos(db, [])  # que esté abierta para el test, sea la hora que sea
    items = [{
        "producto_id": producto(db, "Animal").id,
        "cantidad": 1,
        "opciones": [
            {"opcion_id": opcion(db, "Animal", "Simple").id},
            {"opcion_id": opcion(db, "Animal", "Medallón veggie").id},
        ],
    }]
    sin = [{"producto_id": producto(db, "Animal").id, "cantidad": 1, "opciones": [{"opcion_id": opcion(db, "Animal", "Simple").id}]}]
    a = client.post("/api/tienda/pedidos", json=datos_pedido(db, items=items, telefono="2615550001"))
    b = client.post("/api/tienda/pedidos", json=datos_pedido(db, items=sin, telefono="2615550002"))
    assert a.status_code == 201, a.text
    assert Decimal(str(a.json()["total"])) == Decimal(str(b.json()["total"]))


def test_take_away_con_10_por_ciento(client, db, carta):
    config_inicial.aplicar(db)
    srv.cambiar_turnos(db, [])  # que esté abierta para el test, sea la hora que sea
    p = client.post("/api/tienda/pedidos", json=datos_pedido(db, modo="take_away", ubicacion_id=None)).json()
    assert Decimal(str(p["descuento_monto"])) == Decimal(str(p["subtotal"])) * Decimal("0.1")


def test_la_tienda_queda_con_el_horario_real(db, carta):
    config_inicial.aplicar(db)
    # martes 21:00 abierta hasta las 00:30; domingo a la noche cerrada
    martes = srv.estado_tienda(db, datetime(2026, 11, 24, 21, 0, tzinfo=MZA))
    assert martes["abierto"] and martes["cierra_a"] == time(0, 30)
    domingo = srv.estado_tienda(db, datetime(2026, 11, 29, 21, 0, tzinfo=MZA))
    assert not domingo["abierto"]


def test_el_panel_ve_lo_que_dejo_el_script(client, db, carta):
    config_inicial.aplicar(db)
    admin = crear_usuario(db, Rol.admin)
    r = client.get("/api/config", headers=headers(admin)).json()
    assert r["descuento_takeaway_pct"] == 10 and r["usar_ticketera"] is False
    assert len(r["turnos"]) == 6
