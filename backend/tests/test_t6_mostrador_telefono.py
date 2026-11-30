"""Tarea 6 · 3: teléfono opcional en el mostrador, recibo y historial de clientes."""
import pytest

from app.models import Cliente
from tests.conftest import hacer_pedido, headers, id_de
from tests.test_renzo_mostrador import vender


def cliente(db, telefono="2615550142"):
    db.expire_all()
    return db.query(Cliente).filter_by(telefono=telefono).one_or_none()


@pytest.mark.parametrize("escrito", ["2615550142", "+54 9 261 555-0142", "0261 15 555 0142", "(261) 555 0142"])
def test_se_guarda_normalizado(client, db, carta, cantina, escrito):
    r = vender(client, cantina, db, telefono=escrito)
    assert r.status_code == 201, r.text
    assert r.json()["telefono"] == "2615550142"


@pytest.mark.parametrize("vacio", [None, "", "   "])
def test_es_opcional(client, db, carta, cantina, vacio):
    r = vender(client, cantina, db, telefono=vacio)
    assert r.status_code == 201, r.text
    assert r.json()["telefono"] == ""


@pytest.mark.parametrize("malo", ["123", "abc", "4615550142", "26155501420000"])
def test_mal_escrito_se_rechaza(client, db, carta, cantina, malo):
    r = vender(client, cantina, db, telefono=malo)
    assert r.status_code == 422
    assert "no parece válido" in r.text


def test_con_telefono_sale_el_recibo(client, db, carta, cantina):
    p = vender(client, cantina, db, metodo="tarjeta", telefono="261 555 0142").json()
    r = client.get(f"/api/panel/pedidos/{p['id']}/recibo-whatsapp", headers=headers(cantina))
    assert r.status_code == 200, r.text
    assert r.json()["link_whatsapp"].startswith("https://wa.me/5492615550142?text=")
    assert "Pagaste con tarjeta" in r.json()["texto"]


def test_suma_al_historial(client, db, carta, cantina):
    vender(client, cantina, db, telefono="2615550142", nombre="Lucas")
    c = cliente(db)
    assert c is not None
    assert c.cantidad_pedidos == 1 and c.total_gastado == 20000
    assert c.nombre == "Lucas"


def test_sin_telefono_no_suma(client, db, carta, cantina):
    vender(client, cantina, db)
    assert db.query(Cliente).count() == 0


def test_se_suma_a_lo_de_la_tienda_y_no_le_pisa_el_nombre(client, db, carta, cantina):
    # Primero pidió por la app (Juan Pérez, cobrado), después compró en el mostrador sin dar nombre
    p = hacer_pedido(client, db)
    client.post(f"/api/panel/pedidos/{id_de(db, p['codigo'])}/cobrar", headers=headers(cantina))
    vender(client, cantina, db, telefono="2615550142")
    c = cliente(db)
    assert c.cantidad_pedidos == 2 and c.total_gastado == 40000
    assert (c.nombre, c.apellido) == ("Juan", "Pérez")
    # Y si en el mostrador dio otro nombre, sigue valiendo el de la app (tiene apellido)
    vender(client, cantina, db, telefono="2615550142", nombre="Juancito")
    c = cliente(db)
    assert c.cantidad_pedidos == 3
    assert (c.nombre, c.apellido) == ("Juan", "Pérez")


def test_cancelar_lo_saca_del_historial(client, db, carta, cantina, admin):
    p = vender(client, cantina, db, telefono="2615550142").json()
    assert cliente(db).cantidad_pedidos == 1
    client.patch(f"/api/panel/pedidos/{p['id']}/estado", json={"estado": "cancelado"}, headers=headers(cantina))
    c = cliente(db)
    assert c.cantidad_pedidos == 0 and c.total_gastado == 0


def test_reintento_no_suma_dos_veces(client, db, carta, cantina):
    vender(client, cantina, db, telefono="2615550142", clave="llave-de-prueba-123456")
    r = vender(client, cantina, db, telefono="2615550142", clave="llave-de-prueba-123456")
    assert r.status_code == 200
    assert cliente(db).cantidad_pedidos == 1
