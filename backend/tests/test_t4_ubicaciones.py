"""Tarea 4, paso 1: las canchas en una tabla (ubicaciones) que maneja Renzo."""
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from app.config import settings
from tests.conftest import headers
from tests.test_ws import ws_panel

BACKEND = Path(__file__).resolve().parent.parent
CANCHAS = [f"Cancha {n}" for n in range(1, 13)]


def nombres(lista):
    return [u["nombre"] for u in lista]


def config(client, admin):
    return client.get("/api/config", headers=headers(admin)).json()


def test_arranca_con_12_canchas(client, admin):
    assert nombres(client.get("/api/tienda/estado").json()["ubicaciones"]) == CANCHAS
    todas = config(client, admin)["ubicaciones"]
    assert nombres(todas) == CANCHAS and all(u["activa"] for u in todas)


def test_renombrar(client, admin):
    u = config(client, admin)["ubicaciones"][0]
    r = client.patch(f"/api/config/ubicaciones/{u['id']}", json={"nombre": "  Cancha   1 (techada) "}, headers=headers(admin))
    assert r.status_code == 200, r.text
    assert r.json()["ubicaciones"][0]["nombre"] == "Cancha 1 (techada)"
    assert client.get("/api/tienda/estado").json()["ubicaciones"][0]["nombre"] == "Cancha 1 (techada)"


def test_apagar_y_prender(client, admin):
    u = config(client, admin)["ubicaciones"][11]
    client.patch(f"/api/config/ubicaciones/{u['id']}", json={"activa": False}, headers=headers(admin))
    # La tienda ya no la ofrece, Configuración sí la sigue mostrando
    assert "Cancha 12" not in nombres(client.get("/api/tienda/estado").json()["ubicaciones"])
    assert config(client, admin)["ubicaciones"][11]["activa"] is False
    client.patch(f"/api/config/ubicaciones/{u['id']}", json={"activa": True}, headers=headers(admin))
    assert "Cancha 12" in nombres(client.get("/api/tienda/estado").json()["ubicaciones"])


def test_agregar_va_al_final(client, admin):
    r = client.post("/api/config/ubicaciones", json={"nombre": "Quincho"}, headers=headers(admin))
    assert r.status_code == 201, r.text
    assert nombres(r.json()["ubicaciones"]) == CANCHAS + ["Quincho"]


def test_reordenar(client, admin):
    ids = [u["id"] for u in config(client, admin)["ubicaciones"]]
    nuevo = ids[::-1]
    r = client.put("/api/config/ubicaciones/orden", json={"ids": nuevo}, headers=headers(admin))
    assert r.status_code == 200, r.text
    assert [u["id"] for u in r.json()["ubicaciones"]] == nuevo
    assert nombres(client.get("/api/tienda/estado").json()["ubicaciones"]) == CANCHAS[::-1]


def test_reordenar_tiene_que_mandar_todas(client, admin):
    ids = [u["id"] for u in config(client, admin)["ubicaciones"]]
    for malo in (ids[:-1], ids + [999], ids[:-1] + [ids[0]]):
        assert client.put("/api/config/ubicaciones/orden", json={"ids": malo}, headers=headers(admin)).status_code == 400


@pytest.mark.parametrize("nombre", ["", "   ", "x" * 41, "cancha 3"])
def test_nombres_que_no_van(client, admin, nombre):
    r = client.post("/api/config/ubicaciones", json={"nombre": nombre}, headers=headers(admin))
    assert r.status_code in (400, 422)
    assert len(config(client, admin)["ubicaciones"]) == 12


def test_renombrar_a_una_que_ya_existe(client, admin):
    u = config(client, admin)["ubicaciones"][0]
    r = client.patch(f"/api/config/ubicaciones/{u['id']}", json={"nombre": "CANCHA 2"}, headers=headers(admin))
    assert r.status_code == 400
    # A sí misma con otra mayúscula sí
    r = client.patch(f"/api/config/ubicaciones/{u['id']}", json={"nombre": "CANCHA 1"}, headers=headers(admin))
    assert r.status_code == 200


def test_no_existe(client, admin):
    assert client.patch("/api/config/ubicaciones/999", json={"activa": False}, headers=headers(admin)).status_code == 404


def test_solo_admin(client, admin, cantina, cocina):
    u = config(client, admin)["ubicaciones"][0]
    for usuario in (cantina, cocina):
        h = headers(usuario)
        assert client.post("/api/config/ubicaciones", json={"nombre": "X"}, headers=h).status_code == 403
        assert client.patch(f"/api/config/ubicaciones/{u['id']}", json={"activa": False}, headers=h).status_code == 403
        assert client.put("/api/config/ubicaciones/orden", json={"ids": [u["id"]]}, headers=h).status_code == 403


def test_cambiar_avisa_a_los_paneles(client, admin, cantina):
    u = config(client, admin)["ubicaciones"][0]
    with ws_panel(client, cantina) as ws:
        client.patch(f"/api/config/ubicaciones/{u['id']}", json={"activa": False}, headers=headers(admin))
        assert ws.receive_json() == {"evento": "config_actualizada"}


def test_migracion_carga_las_12(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'vieja.db').as_posix()}"
    monkeypatch.setattr(settings, "database_url", url)
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    command.upgrade(cfg, "f1a7c3e5b902")
    motor = create_engine(url)
    with motor.connect() as con:
        filas = con.execute(text("SELECT nombre, orden, activa FROM ubicaciones ORDER BY orden")).all()
    assert [f[0] for f in filas] == CANCHAS
    assert [f[1] for f in filas] == list(range(12)) and all(f[2] for f in filas)
    command.downgrade(cfg, "e3b8d5c2a9f0")
    with motor.connect() as con:
        assert "ubicaciones" not in [r[0] for r in con.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))]
    motor.dispose()
