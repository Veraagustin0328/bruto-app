"""Tarea 6 · 1: el texto del recibo y GET /api/panel/pedidos/{id}/recibo-whatsapp."""
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

from app.config import settings
from app.models import Pedido, Rol
from app.services import recibo
from tests.conftest import crear_usuario, hacer_pedido, headers, id_de, producto
from tests.test_renzo_mostrador import vender


def pedir_recibo(client, usuario, pedido_id):
    return client.get(f"/api/panel/pedidos/{pedido_id}/recibo-whatsapp", headers=headers(usuario))


def con_telefono(db, pedido_id, telefono="2615550142"):
    # El mostrador con teléfono llega en la sección 3: acá lo pongo a mano
    p = db.get(Pedido, pedido_id)
    p.telefono = telefono
    db.commit()
    return pedido_id


def cobrado(client, db, cantina, **kwargs):
    # Un pedido de la tienda en efectivo, ya cobrado
    p = hacer_pedido(client, db, **kwargs)
    pid = id_de(db, p["codigo"])
    r = client.post(f"/api/panel/pedidos/{pid}/cobrar", headers=headers(cantina))
    assert r.status_code == 200, r.text
    return p, pid


# ---------- el texto ----------


def test_el_texto_trae_todo(client, db, carta, cantina):
    p, pid = cobrado(client, db, cantina)
    r = pedir_recibo(client, cantina, pid)
    assert r.status_code == 200, r.text
    texto = r.json()["texto"]
    renglones = texto.split("\n")
    # Formato de la Tarea 7 (sin emojis). En la Tarea 6 era "🔥 *BRUTO...*" y "Pedido *#001* · fecha"
    assert renglones[0] == "*BRUTO Food & Grill*"
    assert renglones[1] == "Recibo del pedido *#001*"
    assert " · " in renglones[2]
    assert "1x Animal doble, 2x extra carne y queso: $20.000" in renglones
    assert "*Total: $20.000*" in renglones
    assert "Pagaste en efectivo" in renglones
    codigo_corto = db.get(Pedido, pid).codigo_corto
    assert f"Ver tu recibo: {settings.frontend_url}/r/{codigo_corto}" in renglones
    assert renglones[-1] == "¡Gracias por elegir BRUTO!"
    # Sin descuento no hay renglón de descuento ni de subtotal
    assert "Descuento" not in texto and "Subtotal" not in texto


def test_fecha_y_hora_de_mendoza(db, carta):
    # 00:15 UTC del 27 = 21:15 del 26 en Mendoza. Sin zona (SQLite) se toma como UTC
    assert recibo.fecha_hora(datetime(2026, 11, 27, 0, 15, tzinfo=timezone.utc)) == "26/11/2026 · 21:15"
    assert recibo.fecha_hora(datetime(2026, 11, 27, 0, 15)) == "26/11/2026 · 21:15"


def test_pesos():
    assert recibo.pesos(20000) == "$20.000"
    assert recibo.pesos(1800) == "$1.800"
    assert recibo.pesos(950) == "$950"
    assert recibo.pesos(1234567) == "$1.234.567"
    assert recibo.pesos("12500.50") == "$12.500,50"


def test_descuento_take_away(client, db, carta, admin, cantina):
    client.patch("/api/config", json={"descuento_takeaway_pct": 10}, headers=headers(admin))
    _, pid = cobrado(client, db, cantina, modo="take_away", ubicacion_id=None)
    texto = pedir_recibo(client, cantina, pid).json()["texto"]
    assert "Subtotal: $20.000" in texto
    assert "Descuento take away 10%: -$2.000" in texto
    assert "*Total: $18.000*" in texto


def test_descuento_del_mostrador_en_pesos_y_en_porcentaje(client, db, carta, cantina):
    a = vender(client, cantina, db, descuento={"tipo": "monto", "valor": 2500, "motivo": "amigo"}).json()["id"]
    b = vender(client, cantina, db, descuento={"tipo": "porcentaje", "valor": 15}).json()["id"]
    ta = pedir_recibo(client, cantina, con_telefono(db, a)).json()["texto"]
    tb = pedir_recibo(client, cantina, con_telefono(db, b)).json()["texto"]
    assert "Descuento: -$2.500" in ta and "*Total: $17.500*" in ta
    # El motivo es interno de la cantina: al cliente no le llega
    assert "amigo" not in ta
    assert "Descuento 15%: -$3.000" in tb and "*Total: $17.000*" in tb


def test_varios_items_y_metodos(client, db, carta, cantina):
    items = [
        {"producto_id": producto(db, "Animal").id, "cantidad": 2, "opciones": [
            {"opcion_id": next(o.id for g in producto(db, "Animal").grupos for o in g.opciones if o.nombre == "Simple")},
        ]},
    ]
    r = vender(client, cantina, db, metodo="transferencia", items=items)
    assert r.status_code == 201, r.text
    pedido = db.get(Pedido, con_telefono(db, r.json()["id"]))
    unitario = pedido.items[0].precio_unitario
    texto = pedir_recibo(client, cantina, pedido.id).json()["texto"]
    assert f"2x Animal simple: {recibo.pesos(unitario * 2)}" in texto
    assert "Pagaste por transferencia" in texto


# ---------- el link de wa.me ----------


def test_link_de_whatsapp(client, db, carta, cantina):
    _, pid = cobrado(client, db, cantina, telefono="+54 9 261 555-0142")
    datos = pedir_recibo(client, cantina, pid).json()
    assert datos["telefono"] == "5492615550142"
    link = urlparse(datos["link_whatsapp"])
    assert (link.scheme, link.netloc, link.path) == ("https", "wa.me", "/5492615550142")
    # El texto va codificado entero y vuelve igualito (tildes, $, saltos de línea)
    assert parse_qs(link.query)["text"] == [datos["texto"]]
    crudo = datos["link_whatsapp"].split("?text=", 1)[1]
    for caracter in ("\n", " ", "$", "*", "#", "&", "¡"):
        assert caracter not in crudo
    assert "%0A" in crudo and "%24" in crudo and "%C2%A1" in crudo


def test_link_del_recibo_usa_frontend_url(client, db, carta, cantina, monkeypatch):
    monkeypatch.setattr(settings, "frontend_url", "https://pedidos.bruto.com/")
    p, pid = cobrado(client, db, cantina)
    datos = pedir_recibo(client, cantina, pid).json()
    corto = db.get(Pedido, pid).codigo_corto
    assert datos["link_recibo"] == f"https://pedidos.bruto.com/r/{corto}"
    # En el texto va sin https:// (WhatsApp lo reconoce igual)
    assert f"Ver tu recibo: pedidos.bruto.com/r/{corto}" in datos["texto"]
    assert "https://" not in datos["texto"]


# ---------- errores ----------


def test_sin_pagar_da_error(client, db, carta, cantina):
    p = hacer_pedido(client, db)
    r = pedir_recibo(client, cantina, id_de(db, p["codigo"]))
    assert r.status_code == 400
    assert "no está pagado" in r.json()["detail"]


def test_mp_sin_pagar_da_error(client, db, carta, cantina):
    p = hacer_pedido(client, db, metodo_pago="mercadopago")
    r = pedir_recibo(client, cantina, id_de(db, p["codigo"]))
    assert r.status_code == 400


def test_sin_telefono_da_error(client, db, carta, cantina):
    r = vender(client, cantina, db)
    r = pedir_recibo(client, cantina, r.json()["id"])
    assert r.status_code == 400
    assert "no tiene teléfono" in r.json()["detail"]


def test_cancelado_da_error(client, db, carta, cantina):
    pid = con_telefono(db, vender(client, cantina, db).json()["id"])
    client.patch(f"/api/panel/pedidos/{pid}/estado", json={"estado": "cancelado"}, headers=headers(cantina))
    r = pedir_recibo(client, cantina, pid)
    assert r.status_code == 400
    assert "cancelado" in r.json()["detail"]


def test_no_existe(client, cantina):
    assert pedir_recibo(client, cantina, 999).status_code == 404


# ---------- quién puede ----------


def test_admin_puede(client, db, carta, cantina, admin):
    _, pid = cobrado(client, db, cantina)
    assert pedir_recibo(client, admin, pid).status_code == 200


def test_cocina_no_puede(client, db, carta, cantina):
    _, pid = cobrado(client, db, cantina)
    cocina = crear_usuario(db, Rol.cocina)
    assert pedir_recibo(client, cocina, pid).status_code == 403


def test_sin_login_no(client, db, carta, cantina):
    _, pid = cobrado(client, db, cantina)
    assert client.get(f"/api/panel/pedidos/{pid}/recibo-whatsapp").status_code == 401


def test_pedir_el_recibo_no_cambia_el_pedido(client, db, carta, cantina):
    _, pid = cobrado(client, db, cantina)
    antes = client.get(f"/api/panel/pedidos/{pid}", headers=headers(cantina)).json()
    pedir_recibo(client, cantina, pid)
    assert client.get(f"/api/panel/pedidos/{pid}", headers=headers(cantina)).json() == antes
