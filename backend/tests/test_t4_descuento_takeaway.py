"""Tarea 4, paso 9: % de descuento para los take away de la app."""
import pytest

from tests.conftest import datos_pedido, hacer_pedido, headers


def poner_pct(client, admin, pct):
    return client.patch("/api/config", json={"descuento_takeaway_pct": pct}, headers=headers(admin))


def test_arranca_en_cero(client, db, carta, admin):
    assert client.get("/api/config", headers=headers(admin)).json()["descuento_takeaway_pct"] == 0
    assert client.get("/api/tienda/estado").json()["descuento_takeaway_pct"] == 0
    p = hacer_pedido(client, db, modo="take_away")
    assert p["total"] == 20000 and p["descuento_monto"] == 0 and p["descuento_origen"] is None


def test_se_aplica_al_take_away_en_efectivo(client, db, carta, admin):
    poner_pct(client, admin, 10)
    assert client.get("/api/tienda/estado").json()["descuento_takeaway_pct"] == 10
    p = hacer_pedido(client, db, modo="take_away")
    # Animal doble + 2 extras = 20.000 (con extras incluidos) → -10% = 18.000
    assert p["subtotal"] == 20000 and p["descuento_monto"] == 2000 and p["total"] == 18000
    assert p["descuento_tipo"] == "porcentaje" and p["descuento_valor"] == 10
    assert p["descuento_origen"] == "takeaway" and p["descuento_motivo"] is None


def test_se_aplica_con_mercado_pago_y_mp_cobra_el_total_final(client, db, carta, admin, mp):
    poner_pct(client, admin, 15)
    p = hacer_pedido(client, db, modo="take_away", metodo_pago="mercadopago")
    assert p["total"] == 17000
    assert client.post(f"/api/pagos/{p['codigo']}/preferencia").status_code == 200
    items = mp.preferencias_creadas[0]["items"]
    assert sum(i["unit_price"] * i["quantity"] for i in items) == 17000
    # Paga lo justo y se aprueba
    mp.agregar_pago(3001, p["codigo"], 17000)
    assert client.post(f"/api/pagos/{p['codigo']}/verificar").json()["estado_pago"] == "aprobado"


def test_comer_aca_no_tiene_descuento(client, db, carta, admin):
    poner_pct(client, admin, 10)
    p = hacer_pedido(client, db)
    assert p["modo"] == "comer_adentro" and p["total"] == 20000 and p["descuento_monto"] == 0


def test_mostrador_no_lo_aplica_solo(client, db, carta, admin, cantina):
    poner_pct(client, admin, 10)
    venta = {"items": datos_pedido(db)["items"], "metodo_pago": "efectivo"}
    p = client.post("/api/panel/mostrador", json=venta, headers=headers(cantina)).json()
    assert p["total"] == 20000 and p["descuento_monto"] == 0


def test_redondea_a_pesos(client, db, carta, admin):
    poner_pct(client, admin, 7)
    p = hacer_pedido(client, db, modo="take_away")
    assert p["descuento_monto"] == 1400 and p["total"] == 18600
    # Con medio peso redondea para arriba: 10% de $12.345 = $1.234,50 → $1.235
    from decimal import Decimal

    from app.models import TipoDescuento
    from app.services.pedidos import calcular_descuento

    assert calcular_descuento(Decimal(12345), TipoDescuento.porcentaje, Decimal(10)) == (Decimal(10), Decimal(1235))


def test_cambiarlo_no_toca_los_viejos(client, db, carta, admin):
    poner_pct(client, admin, 10)
    viejo = hacer_pedido(client, db, modo="take_away")
    poner_pct(client, admin, 20)
    nuevo = hacer_pedido(client, db, modo="take_away", telefono="2615550001")
    assert client.get(f"/api/tienda/pedidos/{viejo['codigo']}").json()["total"] == 18000
    assert nuevo["total"] == 16000 and nuevo["descuento_valor"] == 20


@pytest.mark.parametrize("pct", [-1, 51, 100, 10.5])
def test_rango(client, admin, pct):
    assert poner_pct(client, admin, pct).status_code == 422


def test_cincuenta_va(client, admin):
    assert poner_pct(client, admin, 50).json()["descuento_takeaway_pct"] == 50


def test_solo_admin(client, cantina):
    assert poner_pct(client, cantina, 10).status_code == 403


def test_la_caja_cuenta_el_descuento_de_take_away(client, db, carta, admin, cantina):
    poner_pct(client, admin, 10)
    p = hacer_pedido(client, db, modo="take_away")
    from tests.conftest import id_de

    client.post(f"/api/panel/pedidos/{id_de(db, p['codigo'])}/cobrar", headers=headers(cantina))
    c = client.get("/api/panel/caja", headers=headers(admin)).json()
    assert c["descuentos"] == 2000 and c["vendido"] == 18000
    assert c["con_descuento"][0]["descuento_origen"] == "takeaway" and c["con_descuento"][0]["descuento_por"] is None
