"""Tarea 4, paso 2: comer acá elige una ubicación de la tabla, sin texto libre."""
import pytest

from tests.conftest import datos_pedido, hacer_pedido, headers, ubicacion_id


def test_comer_aca_con_una_cancha(client, db, carta):
    p = hacer_pedido(client, db, ubicacion_id=ubicacion_id(db, "Cancha 7"))
    assert p["modo"] == "comer_adentro" and p["ubicacion"] == "Cancha 7"


def test_texto_libre_no_va(client, db, carta):
    # Lo de antes ("frente a la cancha 3" escrito a mano) ya no alcanza
    datos = datos_pedido(db, ubicacion="frente a la cancha 3")
    datos.pop("ubicacion_id")
    r = client.post("/api/tienda/pedidos", json=datos)
    assert r.status_code == 422


def test_ubicacion_que_no_existe(client, db, carta):
    r = client.post("/api/tienda/pedidos", json=datos_pedido(db, ubicacion_id=999))
    assert r.status_code == 400
    assert "Elegí otra" in r.json()["detail"]


def test_ubicacion_apagada(client, db, carta, admin):
    uid = ubicacion_id(db, "Cancha 4")
    client.patch(f"/api/config/ubicaciones/{uid}", json={"activa": False}, headers=headers(admin))
    r = client.post("/api/tienda/pedidos", json=datos_pedido(db, ubicacion_id=uid))
    assert r.status_code == 400


def test_renombrar_no_cambia_los_pedidos_viejos(client, db, carta, admin):
    uid = ubicacion_id(db, "Cancha 4")
    p = hacer_pedido(client, db, ubicacion_id=uid)
    client.patch(f"/api/config/ubicaciones/{uid}", json={"nombre": "Cancha cuatro"}, headers=headers(admin))
    assert client.get(f"/api/tienda/pedidos/{p['codigo']}").json()["ubicacion"] == "Cancha 4"
    assert hacer_pedido(client, db, ubicacion_id=uid)["ubicacion"] == "Cancha cuatro"


@pytest.mark.parametrize("uid", ["cancha 3", -1, 1.5])
def test_id_raro(client, db, carta, uid):
    assert client.post("/api/tienda/pedidos", json=datos_pedido(db, ubicacion_id=uid)).status_code in (400, 422)
