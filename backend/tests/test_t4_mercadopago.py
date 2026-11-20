"""Tarea 4, paso 4: Mercado Pago con el monto final y sin credenciales = solo efectivo."""
from decimal import Decimal

import pytest

from app.config import settings
from app.models import Pedido
from app.services import pagos
from tests.conftest import datos_pedido, hacer_pedido, id_de


@pytest.fixture
def sin_credenciales(monkeypatch):
    # Como el servidor de verdad sin MP_ACCESS_TOKEN
    monkeypatch.setattr(settings, "mp_access_token", "")
    monkeypatch.setattr(pagos, "mp_configurado", lambda: bool(settings.mp_access_token))


def test_con_credenciales_se_ofrece(client, mp):
    assert client.get("/api/tienda/estado").json()["mercadopago"] is True


def test_sin_credenciales_no_se_ofrece(client, sin_credenciales):
    r = client.get("/api/tienda/estado")
    assert r.status_code == 200
    assert r.json()["mercadopago"] is False


def test_sin_credenciales_no_entra_un_pedido_con_mp(client, db, carta, sin_credenciales):
    r = client.post("/api/tienda/pedidos", json=datos_pedido(db, metodo_pago="mercadopago"))
    assert r.status_code == 400
    assert "efectivo" in r.json()["detail"]
    assert db.query(Pedido).count() == 0
    # En efectivo anda normal
    assert hacer_pedido(client, db)["metodo_pago"] == "efectivo"


def test_mp_configurado_mira_el_token(monkeypatch):
    monkeypatch.undo()  # sin el autouse de conftest
    monkeypatch.setattr(settings, "mp_access_token", "")
    assert pagos.mp_configurado() is False
    monkeypatch.setattr(settings, "mp_access_token", "APP_USR-algo")
    assert pagos.mp_configurado() is True


def test_flujo_completo(client, db, carta, mp):
    # Pagar con MP → init_point de Checkout Pro → vuelve a /pedido/:codigo → verificar
    p = hacer_pedido(client, db, metodo_pago="mercadopago")
    assert p["estado"] == "pendiente_pago"
    r = client.post(f"/api/pagos/{p['codigo']}/preferencia")
    assert r.status_code == 200
    assert r.json()["link_pago"].startswith("https://")
    pref = mp.preferencias_creadas[0]
    vuelta = f"{settings.frontend_url}/pedido/{p['codigo']}"
    assert pref["back_urls"] == {"success": vuelta, "pending": vuelta, "failure": vuelta}
    assert sum(i["unit_price"] * i["quantity"] for i in pref["items"]) == p["total"]

    mp.agregar_pago(1001, p["codigo"], p["total"])
    v = client.post(f"/api/pagos/{p['codigo']}/verificar").json()
    assert v["estado"] == "recibido" and v["estado_pago"] == "aprobado" and v["pago_mp"] == "aprobado"


def test_con_descuento_va_un_solo_renglon_con_el_total(client, db, carta, mp):
    # El descuento todavía no existe acá (pasos 7 y 9): simulo un total menor que la suma
    p = hacer_pedido(client, db, metodo_pago="mercadopago")
    pedido = db.get(Pedido, id_de(db, p["codigo"]))
    pedido.total = Decimal(18000)
    db.commit()

    assert client.post(f"/api/pagos/{p['codigo']}/preferencia").status_code == 200
    items = mp.preferencias_creadas[0]["items"]
    assert len(items) == 1
    assert items[0]["unit_price"] == 18000 and items[0]["quantity"] == 1
    assert items[0]["title"].startswith("BRUTO pedido #001")
