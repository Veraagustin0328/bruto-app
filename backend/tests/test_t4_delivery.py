"""Tarea 4, paso 3: apps de delivery una por una, con prender/apagar."""
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from app.config import settings
from tests.conftest import headers
from tests.test_ws import ws_panel

BACKEND = Path(__file__).resolve().parent.parent
PYA_URL = "https://www.pedidosya.com.ar/restaurantes/mendoza/bruto"


def crear(client, admin, **datos):
    return client.post("/api/config/delivery", json=datos, headers=headers(admin))


def editar(client, admin, app_id, **cambios):
    return client.patch(f"/api/config/delivery/{app_id}", json=cambios, headers=headers(admin))


def apps_admin(client, admin):
    return client.get("/api/config", headers=headers(admin)).json()["apps_delivery"]


def apps_tienda(client):
    return client.get("/api/tienda/estado").json()["apps_delivery"]


def test_alta_apagada_y_sin_url(client, admin):
    r = crear(client, admin, nombre="PedidosYa")
    assert r.status_code == 201, r.text
    app = r.json()["apps_delivery"][0]
    assert app["nombre"] == "PedidosYa" and app["url"] == "" and app["activa"] is False and app["logo_url"] is None
    # Apagada: el cliente no la ve
    assert apps_tienda(client) == []


def test_prender_y_apagar(client, admin):
    app = crear(client, admin, nombre="PedidosYa", url=PYA_URL).json()["apps_delivery"][0]
    assert editar(client, admin, app["id"], activa=True).status_code == 200
    assert apps_tienda(client) == [{"nombre": "PedidosYa", "url": PYA_URL, "logo_url": None}]
    # PedidosYa anda mal hoy: la apagan
    editar(client, admin, app["id"], activa=False)
    assert apps_tienda(client) == []
    # Se queda en Configuración con su link
    assert apps_admin(client, admin)[0]["url"] == PYA_URL


def test_no_se_prende_sin_url(client, admin):
    app = crear(client, admin, nombre="Rappi").json()["apps_delivery"][0]
    r = editar(client, admin, app["id"], activa=True)
    assert r.status_code == 400
    assert "https://" in r.json()["detail"]
    assert crear(client, admin, nombre="Otra", activa=True).status_code == 400


def test_borrar_la_url_de_una_prendida(client, admin):
    app = crear(client, admin, nombre="PedidosYa", url=PYA_URL, activa=True).json()["apps_delivery"][0]
    assert editar(client, admin, app["id"], url="").status_code == 400
    # Apagarla y vaciarla en el mismo cambio sí
    assert editar(client, admin, app["id"], url="", activa=False).status_code == 200


@pytest.mark.parametrize("url", ["pedidosya.com.ar/bruto", "http://pedidosya.com.ar", "https://", "https://con espacio.com"])
def test_url_tiene_que_ser_https(client, admin, url):
    assert crear(client, admin, nombre="PedidosYa", url=url).status_code == 422
    assert apps_admin(client, admin) == []


def test_logo_opcional(client, admin):
    app = crear(client, admin, nombre="PedidosYa", url=PYA_URL, activa=True, logo_url="https://cdn.ejemplo.com/pya.png").json()["apps_delivery"][0]
    assert apps_tienda(client)[0]["logo_url"] == "https://cdn.ejemplo.com/pya.png"
    assert crear(client, admin, nombre="Rappi", logo_url="http://x.com/a.png").status_code == 422
    # Se borra mandando vacío
    editar(client, admin, app["id"], logo_url="")
    assert apps_tienda(client)[0]["logo_url"] is None


def test_editar_nombre_sin_repetir(client, admin):
    a = crear(client, admin, nombre="PedidosYa").json()["apps_delivery"][0]
    crear(client, admin, nombre="Rappi")
    assert editar(client, admin, a["id"], nombre="rappi").status_code == 400
    assert crear(client, admin, nombre="  pedidosya ").status_code == 400
    assert editar(client, admin, a["id"], nombre="  Pedidos   Ya ").json()["apps_delivery"][0]["nombre"] == "Pedidos Ya"


def test_baja(client, admin):
    a = crear(client, admin, nombre="PedidosYa").json()["apps_delivery"][0]
    r = client.delete(f"/api/config/delivery/{a['id']}", headers=headers(admin))
    assert r.status_code == 200 and r.json()["apps_delivery"] == []
    assert client.delete(f"/api/config/delivery/{a['id']}", headers=headers(admin)).status_code == 404


def test_orden(client, admin):
    for n, nombre in enumerate(["PedidosYa", "Rappi", "Uber Eats"]):
        crear(client, admin, nombre=nombre, url=f"https://app{n}.com", activa=True)
    ids = [a["id"] for a in apps_admin(client, admin)]
    r = client.put("/api/config/delivery/orden", json={"ids": ids[::-1]}, headers=headers(admin))
    assert r.status_code == 200
    # Renzo puede cargar la que quiera (Uber Eats incluida), solo no va en el seed
    assert [a["nombre"] for a in apps_tienda(client)] == ["Uber Eats", "Rappi", "PedidosYa"]
    assert client.put("/api/config/delivery/orden", json={"ids": ids[:1]}, headers=headers(admin)).status_code == 400


def test_maximo_10(client, admin):
    for i in range(10):
        assert crear(client, admin, nombre=f"App {i}").status_code == 201
    assert crear(client, admin, nombre="App 11").status_code == 400


def test_solo_admin(client, admin, cantina, cocina):
    a = crear(client, admin, nombre="PedidosYa").json()["apps_delivery"][0]
    for u in (cantina, cocina):
        assert client.post("/api/config/delivery", json={"nombre": "X"}, headers=headers(u)).status_code == 403
        assert client.patch(f"/api/config/delivery/{a['id']}", json={"activa": False}, headers=headers(u)).status_code == 403
        assert client.delete(f"/api/config/delivery/{a['id']}", headers=headers(u)).status_code == 403
    assert client.post("/api/config/delivery", json={"nombre": "X"}).status_code == 401


def test_cambios_avisan_a_los_paneles(client, admin, cantina):
    with ws_panel(client, cantina) as ws:
        crear(client, admin, nombre="PedidosYa")
        assert ws.receive_json() == {"evento": "config_actualizada"}


# ---------- migración ----------


def alembic_en(url: str) -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    return cfg


def test_migracion_seed_y_las_que_ya_estaban(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'vieja.db').as_posix()}"
    monkeypatch.setattr(settings, "database_url", url)
    cfg = alembic_en(url)
    motor = create_engine(url)

    # Antes: Renzo ya había cargado PedidosYa con su link
    command.upgrade(cfg, "f1a7c3e5b902")
    with motor.begin() as con:
        con.execute(text(f"INSERT INTO apps_delivery (nombre, link, orden) VALUES ('Pedidos Ya', '{PYA_URL}', 0)"))
        con.execute(text("INSERT INTO apps_delivery (nombre, link, orden) VALUES ('pedidosya', 'https://otra.com', 1)"))

    command.upgrade(cfg, "a4d2e8f1c6b3")
    with motor.connect() as con:
        filas = con.execute(text("SELECT nombre, url, activa, orden, logo_url FROM apps_delivery ORDER BY orden")).all()
    # Las que estaban quedan prendidas; PedidosYa ya existía (sin importar mayúsculas), solo se suma Rappi apagada
    assert [tuple(f) for f in filas] == [
        ("Pedidos Ya", PYA_URL, 1, 0, None),
        ("pedidosya", "https://otra.com", 1, 1, None),
        ("Rappi", "", 0, 2, None),
    ]

    # Volver atrás: la sin link se va, las otras quedan con su link
    command.downgrade(cfg, "f1a7c3e5b902")
    with motor.connect() as con:
        assert con.execute(text("SELECT nombre, link FROM apps_delivery ORDER BY orden")).all() == [
            ("Pedidos Ya", PYA_URL), ("pedidosya", "https://otra.com"),
        ]
    motor.dispose()


def test_migracion_en_base_vacia(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'nueva.db').as_posix()}"
    monkeypatch.setattr(settings, "database_url", url)
    command.upgrade(alembic_en(url), "a4d2e8f1c6b3")
    motor = create_engine(url)
    with motor.connect() as con:
        filas = con.execute(text("SELECT nombre, url, activa FROM apps_delivery ORDER BY orden")).all()
    assert [tuple(f) for f in filas] == [("PedidosYa", "", 0), ("Rappi", "", 0)]
    motor.dispose()
