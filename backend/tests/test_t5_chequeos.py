"""Tarea 5 · 4: chequeos. Andaba todo; estos tests lo dejan atado para que no se rompa."""
from datetime import datetime, time
from zoneinfo import ZoneInfo

import pytest

from app.models import Rol
from app.schemas.config import TurnoIn
from app.services import config as srv
from tests.conftest import crear_usuario, datos_pedido
from tests.test_renzo_mostrador import vender

MZA = ZoneInfo("America/Argentina/Mendoza")
# Semana del 23/11/2026: lunes 23 ... sábado 28, domingo 29, lunes 30


@pytest.fixture
def lunes_a_sabado(db):
    srv.cambiar_turnos(db, [TurnoIn(dia_semana=d, abre=time(20), cierra=time(0, 30)) for d in range(6)])


def estado(db, dia, hora, minuto=0):
    return srv.estado_tienda(db, datetime(2026, 11, dia, hora, minuto, tzinfo=MZA))


# ---------- domingo cerrado ----------


@pytest.mark.parametrize("hora", [(1, 0), (12, 0), (20, 0), (21, 30), (23, 59)])
def test_domingo_cerrado(db, lunes_a_sabado, hora):
    e = estado(db, 29, *hora)
    assert not e["abierto"] and not e["acepta_pedidos"]
    # El domingo, el lunes es "mañana"
    assert e["mensaje"] == "Ahora estamos cerrados. Abrimos mañana a las 20:00"
    assert e["proxima_apertura"]["dia_semana"] == 0


def test_domingo_00_15_sigue_el_turno_del_sabado(db, lunes_a_sabado):
    e = estado(db, 29, 0, 15)
    assert e["abierto"] and e["cierra_a"] == time(0, 30)


def test_sabado_antes_de_abrir(db, lunes_a_sabado):
    e = estado(db, 28, 19, 0)
    assert e["mensaje"] == "Ahora estamos cerrados. Abrimos hoy a las 20:00"


def test_un_solo_turno_en_la_semana_alcanza_para_cerrar_el_resto(db):
    # "Sin turnos = abierta" vale solo si no hay NINGUNO en toda la semana
    srv.cambiar_turnos(db, [TurnoIn(dia_semana=0, abre=time(20), cierra=time(0, 30))])
    e = estado(db, 29, 21)
    assert not e["abierto"]
    assert e["mensaje"] == "Ahora estamos cerrados. Abrimos mañana a las 20:00"


def test_sin_ningun_turno_esta_abierta(db):
    assert estado(db, 29, 21)["abierto"]


def test_domingo_no_toma_pedidos(client, db, carta, lunes_a_sabado, monkeypatch):
    monkeypatch.setattr(srv, "ahora_local", lambda: datetime(2026, 11, 29, 21, 0, tzinfo=MZA))
    r = client.post("/api/tienda/pedidos", json=datos_pedido(db))
    assert r.status_code == 400
    assert "Abrimos mañana a las 20:00" in r.json()["detail"]


# ---------- mostrador: también la cantina ----------


def test_la_cantina_vende_con_descuento_y_queda_quien_fue(client, db, carta):
    lucas = crear_usuario(db, Rol.cantina, email="lucas@bruto.com")
    lucas.nombre = "Lucas"
    db.commit()
    r = vender(client, lucas, db, descuento={"tipo": "porcentaje", "valor": 10, "motivo": "amigo"})
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["descuento_por"] == "Lucas"
    assert p["descuento_monto"] > 0


def test_la_cocina_no_vende_en_el_mostrador(client, db, carta, cocina):
    assert vender(client, cocina, db).status_code == 403


# ---------- cobro en mostrador: los métodos ----------


@pytest.mark.parametrize("metodo", ["efectivo", "qr", "tarjeta", "transferencia"])
def test_metodos_del_mostrador(client, db, carta, cantina, metodo):
    r = vender(client, cantina, db, metodo)
    assert r.status_code == 201 and r.json()["metodo_pago"] == metodo


def test_mercadopago_online_no_va_en_el_mostrador(client, db, carta, cantina):
    r = vender(client, cantina, db, "mercadopago")
    assert r.status_code == 422
