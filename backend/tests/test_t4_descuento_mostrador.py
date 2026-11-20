"""Tarea 4, paso 7: descuento a mano en el mostrador, y que la app nunca pueda mandar uno."""
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from app.config import settings
from app.models import Rol
from tests.conftest import crear_usuario, datos_pedido, headers

BACKEND = Path(__file__).resolve().parent.parent


def items(db):
    # Animal doble + 2 extra carne y queso = $20.000
    return datos_pedido(db)["items"]


def vender(client, usuario, db, descuento=None, **extra):
    cuerpo = {"items": items(db), "metodo_pago": "efectivo", **extra}
    if descuento is not None:
        cuerpo["descuento"] = descuento
    return client.post("/api/panel/mostrador", json=cuerpo, headers=headers(usuario))


def test_sin_descuento(client, db, carta, cantina):
    p = vender(client, cantina, db).json()
    assert p["subtotal"] == 20000 and p["total"] == 20000 and p["descuento_monto"] == 0
    assert p["descuento_tipo"] is None and p["descuento_origen"] is None and p["descuento_por"] is None


def test_descuento_en_pesos(client, db, carta, cantina):
    r = vender(client, cantina, db, {"tipo": "monto", "valor": 2000, "motivo": "  amigo   de Renzo "})
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["subtotal"] == 20000 and p["descuento_monto"] == 2000 and p["total"] == 18000
    assert p["descuento_tipo"] == "monto" and p["descuento_valor"] == 2000
    assert p["descuento_origen"] == "mostrador"
    assert p["descuento_motivo"] == "amigo de Renzo"
    assert p["descuento_por"] == "Cantina"  # el nombre del usuario que cobró


def test_descuento_en_porcentaje_redondea_a_pesos(client, db, carta, cantina):
    # 20.000 x 7,5% = 1.500 justo; 20.000 x 3,33% = 666 → 666 (sin centavos)
    p = vender(client, cantina, db, {"tipo": "porcentaje", "valor": 7.5}).json()
    assert p["descuento_monto"] == 1500 and p["total"] == 18500 and p["descuento_valor"] == 7.5
    p = vender(client, cantina, db, {"tipo": "porcentaje", "valor": 3.33}).json()
    assert p["descuento_monto"] == 666 and p["total"] == 19334


def test_monto_con_centavos_se_redondea(client, db, carta, cantina):
    p = vender(client, cantina, db, {"tipo": "monto", "valor": 1999.5}).json()
    assert p["descuento_monto"] == 2000 and p["total"] == 18000


def test_cien_por_ciento(client, db, carta, cantina):
    p = vender(client, cantina, db, {"tipo": "porcentaje", "valor": 100, "motivo": "invita la casa"}).json()
    assert p["total"] == 0 and p["descuento_monto"] == 20000


def test_monto_igual_al_subtotal_va(client, db, carta, cantina):
    assert vender(client, cantina, db, {"tipo": "monto", "valor": 20000}).json()["total"] == 0


def test_cero_es_sin_descuento(client, db, carta, cantina):
    p = vender(client, cantina, db, {"tipo": "porcentaje", "valor": 0}).json()
    assert p["descuento_monto"] == 0 and p["descuento_tipo"] is None and p["total"] == 20000


@pytest.mark.parametrize("descuento, codigo", [
    ({"tipo": "porcentaje", "valor": 101}, 422),
    ({"tipo": "porcentaje", "valor": -5}, 422),
    ({"tipo": "monto", "valor": -1}, 422),
    ({"tipo": "monto", "valor": 20001}, 400),  # más que el subtotal
    ({"tipo": "cualquiera", "valor": 10}, 422),
    ({"tipo": "monto", "valor": 100, "motivo": "x" * 121}, 422),
])
def test_descuentos_que_no_van(client, db, carta, cantina, descuento, codigo):
    r = vender(client, cantina, db, descuento)
    assert r.status_code == codigo, r.text
    from app.models import Pedido

    assert db.query(Pedido).count() == 0


def test_el_admin_tambien(client, db, carta, admin):
    p = vender(client, admin, db, {"tipo": "monto", "valor": 500}).json()
    assert p["descuento_por"] == "Admin"


def test_la_cocina_no_puede(client, db, carta, cocina):
    assert vender(client, cocina, db, {"tipo": "monto", "valor": 500}).status_code == 403


# ---------- la app nunca manda descuentos ----------


@pytest.mark.parametrize("campo, valor", [
    ("descuento", {"tipo": "monto", "valor": 5000}),
    ("descuento_monto", 5000),
    ("descuento_tipo", "porcentaje"),
    ("descuento_valor", 50),
    ("descuento_origen", "mostrador"),
])
def test_la_app_no_puede_mandar_descuento(client, db, carta, campo, valor):
    r = client.post("/api/tienda/pedidos", json={**datos_pedido(db), campo: valor})
    assert r.status_code == 422
    assert "descuentos" in r.text.lower()


def test_el_total_de_la_app_se_ignora(client, db, carta):
    # subtotal/total del celu no se usan (lo calcula el backend)
    r = client.post("/api/tienda/pedidos", json={**datos_pedido(db), "total": 1, "subtotal": 1})
    assert r.status_code == 201 and r.json()["total"] == 20000 and r.json()["subtotal"] == 20000


# ---------- caja ----------


def test_caja_con_descuentos(client, db, carta, cantina, admin):
    otro = crear_usuario(db, Rol.cantina, email="lucas@bruto.com")
    otro.nombre = "Lucas"
    db.commit()
    vender(client, cantina, db, {"tipo": "monto", "valor": 2000, "motivo": "amigo de Renzo"})
    vender(client, otro, db, {"tipo": "porcentaje", "valor": 10})
    vender(client, cantina, db)  # sin descuento

    c = client.get("/api/panel/caja", headers=headers(admin)).json()
    assert c["descuentos"] == 4000 and c["pedidos_con_descuento"] == 2
    assert c["vendido"] == 18000 + 18000 + 20000
    lista = c["con_descuento"]
    assert [(x["numero"], x["descuento_monto"], x["descuento_por"], x["descuento_motivo"]) for x in lista] == [
        (1, 2000, "Cantina", "amigo de Renzo"),
        (2, 2000, "Lucas", None),
    ]
    assert lista[1]["descuento_tipo"] == "porcentaje" and lista[1]["descuento_valor"] == 10
    assert lista[0]["subtotal"] == 20000 and lista[0]["total"] == 18000

    h = client.get("/api/panel/caja/historial", headers=headers(admin)).json()
    assert h["dias"][-1]["descuentos"] == 4000 and h["totales"]["descuentos"] == 4000


def test_cancelado_no_suma_descuento(client, db, carta, cantina, admin):
    p = vender(client, cantina, db, {"tipo": "monto", "valor": 2000}).json()
    client.patch(f"/api/panel/pedidos/{p['id']}/estado", json={"estado": "cancelado"}, headers=headers(cantina))
    c = client.get("/api/panel/caja", headers=headers(admin)).json()
    assert c["descuentos"] == 0 and c["con_descuento"] == []


def test_el_panel_ve_el_descuento(client, db, carta, cantina):
    p = vender(client, cantina, db, {"tipo": "monto", "valor": 2000}).json()
    activos = client.get("/api/panel/pedidos", headers=headers(cantina)).json()
    assert activos[0]["descuento_monto"] == 2000 and activos[0]["descuento_por"] == "Cantina"
    assert p["numero"] == 1


# ---------- migración ----------


def test_migracion_subtotal_igual_al_total(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'vieja.db').as_posix()}"
    monkeypatch.setattr(settings, "database_url", url)
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    motor = create_engine(url)
    command.upgrade(cfg, "b7c1d9e4a2f5")
    with motor.begin() as con:
        con.execute(text(
            "INSERT INTO pedidos (codigo, numero, modo, nombre, apellido, telefono, metodo_pago, estado_pago, estado, total, created_at, updated_at) "
            "VALUES ('x1', 1, 'take_away', 'Ana', 'G', '2615550000', 'efectivo', 'aprobado', 'entregado', 12500, '2026-11-01 22:00:00', '2026-11-01 22:00:00')"
        ))
    command.upgrade(cfg, "c3f8a1d6e9b4")
    with motor.connect() as con:
        fila = con.execute(text("SELECT subtotal, total, descuento_monto, descuento_tipo FROM pedidos")).one()
    assert tuple(fila) == (12500, 12500, 0, None)
    command.downgrade(cfg, "b7c1d9e4a2f5")
    with motor.connect() as con:
        assert con.execute(text("SELECT total FROM pedidos")).scalar() == 12500
    motor.dispose()
