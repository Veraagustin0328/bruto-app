"""Tarea 5 · 1: el interruptor "Usar ticketera" (apagado por defecto)."""
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from app.config import settings
from app.models import EstadoPedido, Pedido, Rol
from app.services.pedidos import inicio_jornada
from tests.conftest import crear_usuario, hacer_pedido, headers, id_de
from tests.test_impresion import pendientes, ws_impresion
from tests.test_ws import ws_panel

BACKEND = Path(__file__).resolve().parent.parent


@pytest.fixture
def impresora(db):
    return crear_usuario(db, Rol.impresora)


def prender(client, admin, valor=True):
    r = client.patch("/api/config", json={"usar_ticketera": valor}, headers=headers(admin))
    assert r.status_code == 200, r.text
    return r.json()


# ---------- config ----------


def test_arranca_apagada(client, admin):
    assert client.get("/api/config", headers=headers(admin)).json()["usar_ticketera"] is False


def test_el_admin_la_prende_y_la_apaga(client, admin):
    assert prender(client, admin)["usar_ticketera"] is True
    assert prender(client, admin, False)["usar_ticketera"] is False


def test_la_cantina_no_la_toca(client, cantina):
    r = client.patch("/api/config", json={"usar_ticketera": True}, headers=headers(cantina))
    assert r.status_code == 403


def test_prenderla_avisa_a_los_paneles(client, admin, cantina):
    with ws_panel(client, cantina) as ws:
        prender(client, admin)
        assert ws.receive_json() == {"evento": "config_actualizada"}


@pytest.mark.parametrize("rol", [Rol.cantina, Rol.cocina, Rol.admin])
def test_ajustes_del_panel(client, db, rol):
    u = crear_usuario(db, rol)
    assert client.get("/api/panel/ajustes", headers=headers(u)).json() == {"usar_ticketera": False, "frontend_url": "http://localhost:5173"}


def test_ajustes_del_panel_con_ticketera(client, admin, cantina):
    prender(client, admin)
    assert client.get("/api/panel/ajustes", headers=headers(cantina)).json() == {"usar_ticketera": True, "frontend_url": "http://localhost:5173"}


def test_ajustes_pide_login_y_la_impresora_no(client, impresora):
    assert client.get("/api/panel/ajustes").status_code == 401
    assert client.get("/api/panel/ajustes", headers=headers(impresora)).status_code == 403


# ---------- apagada ----------


def test_apagada_reimprimir_da_error_claro(client, db, cantina, carta):
    pid = id_de(db, hacer_pedido(client, db)["codigo"])
    db.get(Pedido, pid).impreso_at = datetime.now(timezone.utc)
    db.commit()
    r = client.post(f"/api/panel/pedidos/{pid}/reimprimir", headers=headers(cantina))
    assert r.status_code == 400
    assert r.json()["detail"].startswith("La ticketera está apagada")
    db.expire_all()
    assert db.get(Pedido, pid).impreso_at is not None  # no tocó nada


def test_apagada_el_agente_no_recibe_pendientes(client, db, impresora, carta):
    hacer_pedido(client, db)
    r = pendientes(client, impresora)
    assert r.status_code == 200 and r.json() == []


def test_apagada_el_agente_se_conecta_pero_no_le_llega_nada(client, db, impresora, cantina, carta):
    with ws_impresion(client, impresora) as tick, ws_panel(client, cantina) as panel:
        hacer_pedido(client, db)
        # El panel sí se entera
        assert panel.receive_json()["evento"] == "pedido_nuevo"
        # Al agente no le llegó la comanda: lo primero que recibe es el pong
        tick.send_text("ping")
        assert tick.receive_text() == "pong"


def test_apagada_el_pedido_entra_igual_a_la_cocina(client, db, cocina, carta):
    p = hacer_pedido(client, db)
    lista = client.get("/api/panel/pedidos", headers=headers(cocina)).json()
    assert [x["numero"] for x in lista] == [p["numero"]]


def test_apagada_marcar_impreso_no_rompe(client, db, impresora, carta):
    # Un agente que justo imprimió algo antes de que la apaguen
    pid = id_de(db, hacer_pedido(client, db)["codigo"])
    assert client.post(f"/api/impresion/pedidos/{pid}/impreso", headers=headers(impresora)).status_code == 200


# ---------- prendida ----------


def test_prendida_funciona_como_siempre(client, db, admin, impresora, cantina, carta):
    prender(client, admin)
    with ws_impresion(client, impresora) as tick:
        p = hacer_pedido(client, db)
        msg = tick.receive_json()
    assert msg["evento"] == "imprimir" and msg["pedido"]["numero"] == p["numero"]
    pid = id_de(db, p["codigo"])
    assert [x["id"] for x in pendientes(client, impresora).json()] == [pid]
    client.post(f"/api/impresion/pedidos/{pid}/impreso", headers=headers(impresora))
    with ws_impresion(client, impresora) as tick:
        r = client.post(f"/api/panel/pedidos/{pid}/reimprimir", headers=headers(cantina))
        assert r.status_code == 200 and r.json()["impreso_at"] is None
        assert tick.receive_json()["pedido"]["id"] == pid


def test_al_prenderla_no_salen_las_comandas_viejas(client, db, admin, impresora, cantina, carta):
    # Lo que ya estaba en la cocina se vio en la pantalla: no sale todo de golpe
    viejo = id_de(db, hacer_pedido(client, db)["codigo"])
    listo = id_de(db, hacer_pedido(client, db)["codigo"])
    db.get(Pedido, listo).estado = EstadoPedido.listo
    db.commit()
    prender(client, admin)
    assert pendientes(client, impresora).json() == []
    db.expire_all()
    assert db.get(Pedido, viejo).impreso_at is not None
    assert db.get(Pedido, listo).impreso_at is None  # el listo no se toca
    # Lo nuevo sí sale, y lo viejo se puede reimprimir
    nuevo = id_de(db, hacer_pedido(client, db)["codigo"])
    client.post(f"/api/panel/pedidos/{viejo}/reimprimir", headers=headers(cantina))
    assert [x["id"] for x in pendientes(client, impresora).json()] == [viejo, nuevo]


def test_prenderla_dos_veces_no_marca_de_nuevo(client, db, admin, impresora, carta):
    prender(client, admin)
    pid = id_de(db, hacer_pedido(client, db)["codigo"])
    prender(client, admin)  # ya estaba prendida: el pedido nuevo sigue pendiente
    assert [x["id"] for x in pendientes(client, impresora).json()] == [pid]


def test_al_prenderla_no_toca_los_de_ayer(client, db, admin, carta):
    pid = id_de(db, hacer_pedido(client, db)["codigo"])
    db.get(Pedido, pid).created_at = inicio_jornada() - timedelta(hours=1)
    db.commit()
    prender(client, admin)
    db.expire_all()
    assert db.get(Pedido, pid).impreso_at is None


# ---------- migración ----------


def test_migracion_arranca_apagada(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'vieja.db').as_posix()}"
    monkeypatch.setattr(settings, "database_url", url)
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    motor = create_engine(url)
    command.upgrade(cfg, "e8b4f6a2c7d1")
    with motor.begin() as con:
        if con.execute(text("SELECT count(*) FROM configuracion")).scalar() == 0:
            con.execute(text(
                "INSERT INTO configuracion (id, pedidos_pausados, mensaje_cerrado, mensaje_pausado, descuento_takeaway_pct) "
                "VALUES (1, 0, 'c', 'p', 0)"
            ))
    command.upgrade(cfg, "f4c2a8e6b1d3")
    with motor.connect() as con:
        assert con.execute(text("SELECT usar_ticketera FROM configuracion")).scalar() in (0, False)
    command.downgrade(cfg, "e8b4f6a2c7d1")
    with motor.connect() as con:
        columnas = [f[1] for f in con.execute(text("PRAGMA table_info(configuracion)"))]
    assert "usar_ticketera" not in columnas
    motor.dispose()
