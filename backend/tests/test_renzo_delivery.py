"""Cambios de Renzo, paso 1: lista de apps de delivery en vez de un solo link."""
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from app.config import settings
from tests.conftest import headers
from tests.test_ws import ws_panel

BACKEND = Path(__file__).resolve().parent.parent

PYA = {"nombre": "PedidosYa", "link": "https://www.pedidosya.com.ar/restaurantes/mendoza/bruto"}
RAPPI = {"nombre": "Rappi", "link": "https://www.rappi.com.ar/restaurantes/bruto"}


def cargar(client, usuario, apps):
    return client.put("/api/config/delivery", json={"apps": apps}, headers=headers(usuario))


def test_sin_apps_la_tienda_no_tiene_delivery(client, admin):
    assert client.get("/api/tienda/estado").json()["apps_delivery"] == []
    assert client.get("/api/config", headers=headers(admin)).json()["apps_delivery"] == []


def test_cargar_editar_y_borrar_apps(client, admin):
    r = cargar(client, admin, [PYA, RAPPI])
    assert r.status_code == 200, r.text
    assert r.json()["apps_delivery"] == [PYA, RAPPI]
    # La tienda las ve en el mismo orden
    assert client.get("/api/tienda/estado").json()["apps_delivery"] == [PYA, RAPPI]

    # Editar: cambia el link de Rappi y lo pone primero
    rappi_nuevo = {**RAPPI, "link": "https://www.rappi.com.ar/bruto-nuevo"}
    r = cargar(client, admin, [rappi_nuevo, PYA])
    assert r.json()["apps_delivery"] == [rappi_nuevo, PYA]

    # Borrar una
    assert cargar(client, admin, [PYA]).json()["apps_delivery"] == [PYA]
    # Borrar todas
    assert cargar(client, admin, []).json()["apps_delivery"] == []
    assert client.get("/api/tienda/estado").json()["apps_delivery"] == []


def test_limpia_espacios(client, admin):
    r = cargar(client, admin, [{"nombre": "  Pedidos   Ya ", "link": "  https://pedidosya.com.ar/bruto  "}])
    assert r.json()["apps_delivery"] == [{"nombre": "Pedidos Ya", "link": "https://pedidosya.com.ar/bruto"}]


@pytest.mark.parametrize("apps", [
    [{"nombre": "PedidosYa", "link": "pedidosya.com.ar/bruto"}],  # sin https
    [{"nombre": "PedidosYa", "link": "http://pedidosya.com.ar/bruto"}],  # http a secas
    [{"nombre": "PedidosYa", "link": "https://"}],  # vacío
    [{"nombre": "   ", "link": "https://pedidosya.com.ar"}],  # sin nombre
    [{"nombre": "x" * 41, "link": "https://pedidosya.com.ar"}],  # nombre larguísimo
    [PYA, {**PYA, "nombre": "pedidosya"}],  # repetida
    [{"nombre": f"App {i}", "link": f"https://app{i}.com"} for i in range(11)],  # más de 10
])
def test_apps_mal_cargadas(client, admin, apps):
    assert cargar(client, admin, apps).status_code == 422
    # No quedó nada a medias
    assert client.get("/api/tienda/estado").json()["apps_delivery"] == []


def test_solo_el_admin_carga_apps(client, cantina, cocina):
    for u in (cantina, cocina):
        assert cargar(client, u, [PYA]).status_code == 403
    assert client.put("/api/config/delivery", json={"apps": [PYA]}).status_code == 401


def test_cambiar_apps_avisa_a_los_paneles(client, admin, cantina):
    with ws_panel(client, cantina) as ws:
        cargar(client, admin, [PYA])
        assert ws.receive_json() == {"evento": "config_actualizada"}


def test_el_link_viejo_ya_no_existe(client, admin):
    # Si algún front viejo manda link_pedidosya, se ignora (no rompe ni guarda nada)
    r = client.patch("/api/config", json={"link_pedidosya": "https://pedidosya.com.ar"}, headers=headers(admin))
    assert r.status_code == 200
    assert "link_pedidosya" not in r.json()
    assert r.json()["apps_delivery"] == []


# ---------- la migración pasa el link que había ----------


def alembic_en(url: str) -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    return cfg


def test_migracion_pasa_el_link_de_pedidosya(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'vieja.db').as_posix()}"
    monkeypatch.setattr(settings, "database_url", url)
    cfg = alembic_en(url)
    motor = create_engine(url)

    # Una base como la de antes, con el link cargado
    command.upgrade(cfg, "a1c4e9d2b7f3")
    with motor.begin() as con:
        con.execute(text("UPDATE configuracion SET link_pedidosya = 'https://pedidosya.com.ar/bruto' WHERE id = 1"))

    command.upgrade(cfg, "c7e2f9a4d1b6")
    with motor.connect() as con:
        filas = con.execute(text("SELECT nombre, link, orden FROM apps_delivery")).all()
    assert filas == [("PedidosYa", "https://pedidosya.com.ar/bruto", 0)]

    # Y al volver atrás el link vuelve a la configuración
    command.downgrade(cfg, "a1c4e9d2b7f3")
    with motor.connect() as con:
        assert con.execute(text("SELECT link_pedidosya FROM configuracion")).scalar() == "https://pedidosya.com.ar/bruto"
    motor.dispose()


def test_migracion_sin_link_no_crea_apps(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'vieja.db').as_posix()}"
    monkeypatch.setattr(settings, "database_url", url)
    cfg = alembic_en(url)
    command.upgrade(cfg, "c7e2f9a4d1b6")
    motor = create_engine(url)
    with motor.connect() as con:
        assert con.execute(text("SELECT count(*) FROM apps_delivery")).scalar() == 0
    motor.dispose()
