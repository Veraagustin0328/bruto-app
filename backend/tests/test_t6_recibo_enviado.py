"""Tarea 6 · 2: recibo_enviado_at (POST /api/panel/pedidos/{id}/recibo-enviado)."""
from alembic import command
from sqlalchemy import create_engine, inspect

from app.config import settings
from app.models import Rol
from tests.conftest import crear_usuario, hacer_pedido, headers, id_de
from tests.test_migraciones import config_alembic
from tests.test_t6_recibo import cobrado
from tests.test_ws import ws_panel


def enviado(client, usuario, pid):
    return client.post(f"/api/panel/pedidos/{pid}/recibo-enviado", headers=headers(usuario))


def test_arranca_vacio(client, db, carta, cantina):
    _, pid = cobrado(client, db, cantina)
    p = client.get(f"/api/panel/pedidos/{pid}", headers=headers(cantina)).json()
    assert p["recibo_enviado_at"] is None


def test_al_tocar_queda_la_hora(client, db, carta, cantina):
    _, pid = cobrado(client, db, cantina)
    r = enviado(client, cantina, pid)
    assert r.status_code == 200, r.text
    primera = r.json()["recibo_enviado_at"]
    assert primera is not None
    # Y sale en la lista del panel
    lista = client.get("/api/panel/pedidos", headers=headers(cantina)).json()
    # (SQLite pierde la zona al leer: comparo sin la Z)
    assert lista[0]["recibo_enviado_at"].rstrip("Z") == primera.rstrip("Z")


def test_reenviar_pisa_la_hora(client, db, carta, cantina):
    _, pid = cobrado(client, db, cantina)
    a = enviado(client, cantina, pid).json()["recibo_enviado_at"]
    b = enviado(client, cantina, pid).json()["recibo_enviado_at"]
    assert b >= a


def test_mismas_reglas_que_el_recibo(client, db, carta, cantina):
    # Sin pagar no se anota nada
    p = hacer_pedido(client, db)
    pid = id_de(db, p["codigo"])
    r = enviado(client, cantina, pid)
    assert r.status_code == 400 and "no está pagado" in r.json()["detail"]
    assert client.get(f"/api/panel/pedidos/{pid}", headers=headers(cantina)).json()["recibo_enviado_at"] is None


def test_cocina_no(client, db, carta, cantina):
    _, pid = cobrado(client, db, cantina)
    assert enviado(client, crear_usuario(db, Rol.cocina), pid).status_code == 403


def test_avisa_al_panel(client, db, carta, cantina):
    _, pid = cobrado(client, db, cantina)
    with ws_panel(client, cantina) as ws:
        enviado(client, cantina, pid)
        m = ws.receive_json()
    assert m["evento"] == "pedido_actualizado"
    assert m["pedido"]["id"] == pid and m["pedido"]["recibo_enviado_at"] is not None


def test_la_tienda_no_lo_ve(client, db, carta, cantina):
    p, pid = cobrado(client, db, cantina)
    enviado(client, cantina, pid)
    assert "recibo_enviado_at" not in client.get(f"/api/tienda/pedidos/{p['codigo']}").json()


def test_migracion(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'm.db').as_posix()}"
    monkeypatch.setattr(settings, "database_url", url)
    cfg = config_alembic(url)
    command.upgrade(cfg, "b2e7d4a9c6f1")
    columnas = {c["name"] for c in inspect(create_engine(url)).get_columns("pedidos")}
    assert "recibo_enviado_at" in columnas
    command.downgrade(cfg, "f4c2a8e6b1d3")
    columnas = {c["name"] for c in inspect(create_engine(url)).get_columns("pedidos")}
    assert "recibo_enviado_at" not in columnas
