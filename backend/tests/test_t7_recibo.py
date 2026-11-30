"""Tarea 7 · 2: recibo sin emojis y link corto (/r/<codigo_corto>)."""
from datetime import datetime, timezone

from alembic import command
from sqlalchemy import create_engine, text

from app import limites
from app.config import settings
from app.models import Pedido
from app.models.pedido import ALFABETO_CORTO, nuevo_codigo_corto
from tests.conftest import hacer_pedido, headers, id_de, opcion, producto
from tests.test_migraciones import config_alembic


def cuarto_doble(db, cantidad=2):
    return [{
        "producto_id": producto(db, "Cuarto de Libra").id,
        "cantidad": cantidad,
        "opciones": [{"opcion_id": opcion(db, "Cuarto de Libra", "Doble").id}],
    }]


def cobrar(client, db, cantina, codigo):
    pid = id_de(db, codigo)
    assert client.post(f"/api/panel/pedidos/{pid}/cobrar", headers=headers(cantina)).status_code == 200
    return pid


def texto(client, cantina, pid):
    r = client.get(f"/api/panel/pedidos/{pid}/recibo-whatsapp", headers=headers(cantina))
    assert r.status_code == 200, r.text
    return r.json()["texto"]


# ---------- el texto ----------


def test_el_texto_es_igual_al_de_la_tarea(client, db, carta, cantina, monkeypatch):
    monkeypatch.setattr(settings, "frontend_url", "https://brutofood.com.ar")
    p = hacer_pedido(client, db, items=cuarto_doble(db))
    pid = cobrar(client, db, cantina, p["codigo"])
    # Fecha y código fijos para comparar el texto entero
    pedido = db.get(Pedido, pid)
    pedido.created_at = datetime(2026, 11, 26, 10, 50, tzinfo=timezone.utc)  # 07:50 en Mendoza
    pedido.codigo_corto = "K7f2xQ9a"
    db.commit()

    assert texto(client, cantina, pid) == (
        "*BRUTO Food & Grill*\n"
        "Recibo del pedido *#001*\n"
        "26/11/2026 · 07:50\n"
        "\n"
        "2x Cuarto de Libra doble: $29.000\n"
        "\n"
        "*Total: $29.000*\n"
        "Pagaste en efectivo\n"
        "\n"
        "Ver tu recibo: brutofood.com.ar/r/K7f2xQ9a\n"
        "\n"
        "¡Gracias por elegir BRUTO!"
    )


def test_sin_emojis(client, db, carta, cantina, admin):
    # Con descuento, varios items y todo: ningún caracter fuera del plano básico
    client.patch("/api/config", json={"descuento_takeaway_pct": 10}, headers=headers(admin))
    p = hacer_pedido(client, db, modo="take_away", ubicacion_id=None)
    t = texto(client, cantina, cobrar(client, db, cantina, p["codigo"]))
    assert all(ord(c) < 0x2000 or c == "·" for c in t), [c for c in t if ord(c) >= 0x2000]


def test_con_descuento_sale_subtotal_y_descuento(client, db, carta, cantina, admin):
    client.patch("/api/config", json={"descuento_takeaway_pct": 10}, headers=headers(admin))
    p = hacer_pedido(client, db, modo="take_away", ubicacion_id=None, items=cuarto_doble(db))
    renglones = texto(client, cantina, cobrar(client, db, cantina, p["codigo"])).split("\n")
    i = renglones.index("Subtotal: $29.000")
    assert renglones[i + 1] == "Descuento take away 10%: -$2.900"
    assert renglones[i + 2] == "*Total: $26.100*"


def test_mercado_pago(client, db, carta, cantina, mp):
    p = hacer_pedido(client, db, metodo_pago="mercadopago")
    mp.agregar_pago(555, p["codigo"], p["total"])
    client.post(f"/api/pagos/{p['codigo']}/verificar")
    assert "Pagaste con Mercado Pago" in texto(client, cantina, id_de(db, p["codigo"]))


def test_en_local_el_link_queda_con_http(client, db, carta, cantina):
    # http://localhost:5173 sin el http:// WhatsApp no lo toma como link
    p = hacer_pedido(client, db)
    pid = cobrar(client, db, cantina, p["codigo"])
    corto = db.get(Pedido, pid).codigo_corto
    assert f"Ver tu recibo: http://localhost:5173/r/{corto}" in texto(client, cantina, pid)


# ---------- el código corto ----------


def test_codigo_corto_al_crear(client, db, carta):
    p = hacer_pedido(client, db)
    corto = db.get(Pedido, id_de(db, p["codigo"])).codigo_corto
    assert len(corto) == 8 and all(c in ALFABETO_CORTO for c in corto)


def test_sin_caracteres_que_se_confunden():
    for c in "0O1lI":
        assert c not in ALFABETO_CORTO
    codigos = {nuevo_codigo_corto() for _ in range(2000)}
    assert len(codigos) == 2000  # no se repiten
    assert not any(set(c) & set("0O1lI") for c in codigos)


def test_cada_pedido_tiene_el_suyo(client, db, carta):
    a = hacer_pedido(client, db)
    b = hacer_pedido(client, db)
    assert db.get(Pedido, id_de(db, a["codigo"])).codigo_corto != db.get(Pedido, id_de(db, b["codigo"])).codigo_corto


def test_la_tienda_no_muestra_el_codigo_corto(client, db, carta):
    # Solo va en el link del recibo (que se manda al teléfono del cliente)
    p = hacer_pedido(client, db)
    assert "codigo_corto" not in p
    assert "codigo_corto" not in client.get(f"/api/tienda/pedidos/{p['codigo']}").json()


# ---------- GET /api/tienda/r/{codigo_corto} ----------


def test_el_link_corto_trae_el_pedido(client, db, carta):
    p = hacer_pedido(client, db)
    corto = db.get(Pedido, id_de(db, p["codigo"])).codigo_corto
    r = client.get(f"/api/tienda/r/{corto}")
    assert r.status_code == 200
    # Lo mismo que la ruta del código largo (y con el código largo, para seguir en /pedido/:codigo)
    assert r.json() == client.get(f"/api/tienda/pedidos/{p['codigo']}").json()


def test_codigo_que_no_existe(client):
    assert client.get("/api/tienda/r/ABCDEFGH").status_code == 404
    assert client.get("/api/tienda/r/corto").status_code == 404
    assert client.get("/api/tienda/r/0O1lI000").status_code == 404


def test_mayusculas_importan(client, db, carta):
    p = hacer_pedido(client, db)
    pedido = db.get(Pedido, id_de(db, p["codigo"]))
    pedido.codigo_corto = "K7f2xQ9a"
    db.commit()
    assert client.get("/api/tienda/r/K7f2xQ9a").status_code == 200
    assert client.get("/api/tienda/r/k7f2xq9a").status_code == 404


def test_probar_codigos_al_azar_queda_bloqueado(client, db, carta):
    p = hacer_pedido(client, db)
    corto = db.get(Pedido, id_de(db, p["codigo"])).codigo_corto
    for i in range(settings.limite_corto_fallidos):
        assert client.get(f"/api/tienda/r/ZZZZZZZ{ALFABETO_CORTO[i]}").status_code == 404
    # Ya probó demasiados: ni el bueno le anda por un rato
    r = client.get(f"/api/tienda/r/{corto}")
    assert r.status_code == 429
    assert "Esperá unos minutos" in r.json()["detail"]
    # Otra IP (otro celu) no queda bloqueada
    otra = {"X-Forwarded-For": "200.1.2.3"}
    assert client.get(f"/api/tienda/r/{corto}", headers=otra).status_code == 200


def test_abrir_el_link_bueno_muchas_veces_no_bloquea(client, db, carta):
    p = hacer_pedido(client, db)
    corto = db.get(Pedido, id_de(db, p["codigo"])).codigo_corto
    for _ in range(settings.limite_corto_fallidos * 3):
        assert client.get(f"/api/tienda/r/{corto}").status_code == 200


def test_el_bloqueo_se_va_con_el_tiempo(client, db, carta, monkeypatch):
    p = hacer_pedido(client, db)
    corto = db.get(Pedido, id_de(db, p["codigo"])).codigo_corto
    for _ in range(settings.limite_corto_fallidos):
        client.get("/api/tienda/r/ZZZZZZZZ")
    assert client.get(f"/api/tienda/r/{corto}").status_code == 429
    ahora = limites.reloj()
    monkeypatch.setattr(limites, "reloj", lambda: ahora + settings.limite_corto_minutos * 60 + 1)
    assert client.get(f"/api/tienda/r/{corto}").status_code == 200


# ---------- la migración ----------


def test_migracion_le_da_codigo_a_los_pedidos_viejos(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'vieja.db').as_posix()}"
    monkeypatch.setattr(settings, "database_url", url)
    cfg = config_alembic(url)
    command.upgrade(cfg, "b2e7d4a9c6f1")  # la de antes

    motor = create_engine(url)
    with motor.begin() as c:
        for n in (1, 2, 3):
            c.execute(text(
                "INSERT INTO pedidos (codigo, numero, modo, nombre, apellido, telefono, metodo_pago, estado_pago, "
                "estado, subtotal, total, descuento_monto, created_at, updated_at) VALUES "
                f"('cod{n}', {n}, 'take_away', 'Ana', 'G', '2615550000', 'efectivo', 'aprobado', 'entregado', 1000, 1000, 0, '2026-11-01 23:00:00', '2026-11-01 23:00:00')"
            ))

    command.upgrade(cfg, "c9d3e7a1f5b2")
    with motor.connect() as c:
        cortos = [r[0] for r in c.execute(text("SELECT codigo_corto FROM pedidos"))]
    assert len(cortos) == 3 and len(set(cortos)) == 3
    assert all(len(x) == 8 and all(ch in ALFABETO_CORTO for ch in x) for x in cortos)

    command.downgrade(cfg, "b2e7d4a9c6f1")
    command.upgrade(cfg, "head")
