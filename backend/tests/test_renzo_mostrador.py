"""Cambios de Renzo, paso 2: venta mostrador (POST /api/panel/mostrador) y la caja por canal y medio de pago."""
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from app.config import settings
from app.models import (
    EstadoPago as EP,
    EstadoPedido as E,
    MetodoPago as M,
    ModoPedido as Modo,
    Pedido,
    Rol,
)
from tests.conftest import crear_usuario, datos_pedido, hacer_pedido, headers, id_de, producto
from tests.test_impresion import ws_impresion
from tests.test_t3_caja import caja, hist, hora, pedido
from tests.test_ws import ws_panel

BACKEND = Path(__file__).resolve().parent.parent


def items(db):
    # La Animal doble con 2 extra carne y queso: $20.000, como la maqueta
    return datos_pedido(db)["items"]


def vender(client, usuario, db, metodo="efectivo", clave=None, **cambios):
    cuerpo = {"items": items(db), "metodo_pago": metodo, **cambios}
    extra = {"Idempotency-Key": clave} if clave else {}
    return client.post("/api/panel/mostrador", json=cuerpo, headers={**headers(usuario), **extra})


# ---------- crear la venta ----------


def test_la_cantina_vende_en_el_mostrador(client, db, carta, cantina):
    r = vender(client, cantina, db, nombre="  Lucas  ")
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["modo"] == "mostrador"
    assert p["estado"] == "recibido"  # directo a la cocina
    assert p["estado_pago"] == "aprobado"  # ya cobrado
    assert p["metodo_pago"] == "efectivo"
    assert p["total"] == 20000  # lo calcula el backend
    assert p["nombre"] == "Lucas"
    assert p["apellido"] == "" and p["telefono"] == "" and p["ubicacion"] is None
    assert p["numero"] == 1


def test_sin_nombre(client, db, carta, cantina):
    p = vender(client, cantina, db).json()
    assert p["nombre"] == ""
    p = vender(client, cantina, db, nombre="   ").json()
    assert p["nombre"] == ""


def test_comparte_la_numeracion_con_la_tienda(client, db, carta, cantina):
    assert hacer_pedido(client, db)["numero"] == 1
    assert vender(client, cantina, db).json()["numero"] == 2
    assert hacer_pedido(client, db)["numero"] == 3


@pytest.mark.parametrize("metodo", ["efectivo", "qr", "tarjeta", "transferencia"])
def test_los_cuatro_medios_de_pago(client, db, carta, cantina, metodo):
    r = vender(client, cantina, db, metodo)
    assert r.status_code == 201, r.text
    assert r.json()["metodo_pago"] == metodo and r.json()["estado_pago"] == "aprobado"


def test_mercado_pago_online_no_va_en_el_mostrador(client, db, carta, cantina):
    assert vender(client, cantina, db, "mercadopago").status_code == 422


def test_el_precio_lo_pone_el_backend(client, db, carta, cantina):
    cuerpo_trucho = {
        "items": [{**items(db)[0], "precio_unitario": 1}],
        "metodo_pago": "tarjeta",
        "total": 1,
    }
    r = client.post("/api/panel/mostrador", json=cuerpo_trucho, headers=headers(cantina))
    assert r.status_code == 201 and r.json()["total"] == 20000


def test_mismas_reglas_que_la_tienda(client, db, carta, cantina):
    # Sin elegir tamaño (obligatorio)
    sin_tamanio = [{"producto_id": producto(db, "Animal").id, "cantidad": 1, "opciones": []}]
    r = client.post("/api/panel/mostrador", json={"items": sin_tamanio, "metodo_pago": "efectivo"}, headers=headers(cantina))
    assert r.status_code == 400 and "tamaño" in r.json()["detail"].lower()

    # Producto apagado
    pep = producto(db, "Pepperoni")
    r = client.post(
        "/api/panel/mostrador",
        json={"items": [{"producto_id": pep.id, "cantidad": 1}], "metodo_pago": "efectivo"},
        headers=headers(cantina),
    )
    assert r.status_code == 400 and "no está disponible" in r.json()["detail"]

    # Sin items
    r = client.post("/api/panel/mostrador", json={"items": [], "metodo_pago": "efectivo"}, headers=headers(cantina))
    assert r.status_code == 422


def test_nota_por_item(client, db, carta, cantina):
    it = [{**items(db)[0], "nota": "  sin pepinillos "}]
    p = client.post("/api/panel/mostrador", json={"items": it, "metodo_pago": "qr"}, headers=headers(cantina)).json()
    assert p["items"][0]["nota"] == "sin pepinillos"


def test_quien_puede_vender(client, db, carta, admin, cocina):
    assert vender(client, admin, db).status_code == 201
    assert vender(client, cocina, db).status_code == 403
    impresora = crear_usuario(db, Rol.impresora)
    assert vender(client, impresora, db).status_code == 403
    r = client.post("/api/panel/mostrador", json={"items": items(db), "metodo_pago": "efectivo"})
    assert r.status_code == 401


def test_sin_los_limites_de_la_tienda(client, db, carta, cantina):
    # La tienda corta en 5 por IP; el mostrador no
    for _ in range(settings.limite_pedidos_por_ip + 3):
        assert vender(client, cantina, db).status_code == 201


def test_vende_aunque_la_tienda_este_pausada(client, db, carta, cantina):
    client.put("/api/config/pausa", json={"pausado": True}, headers=headers(cantina))
    assert client.post("/api/tienda/pedidos", json=datos_pedido(db)).status_code == 400
    assert vender(client, cantina, db).status_code == 201


def test_reintento_con_la_misma_clave_no_duplica(client, db, carta, cantina):
    r1 = vender(client, cantina, db, clave="ticket-caja-0001")
    r2 = vender(client, cantina, db, clave="ticket-caja-0001")
    assert r1.status_code == 201 and r2.status_code == 200
    assert r1.json()["id"] == r2.json()["id"]
    assert db.query(Pedido).count() == 1
    assert vender(client, cantina, db, clave="no vale!").status_code == 400


# ---------- la tienda no puede usar lo del mostrador ----------


@pytest.mark.parametrize("cambios", [
    {"modo": "mostrador"},
    {"metodo_pago": "qr"},
    {"metodo_pago": "tarjeta"},
    {"metodo_pago": "transferencia"},
])
def test_la_tienda_no_acepta_lo_del_mostrador(client, db, carta, cambios):
    r = client.post("/api/tienda/pedidos", json=datos_pedido(db, **cambios))
    assert r.status_code == 422


# ---------- llega a la cocina y a la ticketera ----------


def test_avisa_al_panel_y_a_la_ticketera(client, db, carta, cantina, cocina, con_ticketera):
    impresora = crear_usuario(db, Rol.impresora)
    with ws_panel(client, cocina) as panel, ws_impresion(client, impresora) as tick:
        p = vender(client, cantina, db, nombre="Lucas").json()
        msj = panel.receive_json()
        assert msj["evento"] == "pedido_nuevo" and msj["pedido"]["id"] == p["id"]
        assert msj["pedido"]["modo"] == "mostrador"
        msj = tick.receive_json()
        assert msj["evento"] == "imprimir" and msj["pedido"]["id"] == p["id"]


def test_la_cocina_lo_ve_y_sale_en_la_ticketera(client, db, carta, cantina, cocina, con_ticketera):
    p = vender(client, cantina, db).json()
    lista = client.get("/api/panel/pedidos", headers=headers(cocina)).json()
    assert [x["id"] for x in lista] == [p["id"]]
    impresora = crear_usuario(db, Rol.impresora)
    pend = client.get("/api/impresion/pendientes", headers=headers(impresora)).json()
    assert [x["id"] for x in pend] == [p["id"]]


def test_se_entrega_sin_cobrar_de_nuevo(client, db, carta, cantina):
    p = vender(client, cantina, db, "tarjeta").json()
    for estado in ("en_preparacion", "listo", "entregado"):
        r = client.patch(f"/api/panel/pedidos/{p['id']}/estado", json={"estado": estado}, headers=headers(cantina))
        assert r.status_code == 200, r.text


def test_no_se_cobra_dos_veces(client, db, carta, cantina):
    efectivo = vender(client, cantina, db).json()
    r = client.post(f"/api/panel/pedidos/{efectivo['id']}/cobrar", headers=headers(cantina))
    assert r.status_code == 400 and "ya estaba cobrado" in r.json()["detail"]
    tarjeta = vender(client, cantina, db, "tarjeta").json()
    r = client.post(f"/api/panel/pedidos/{tarjeta['id']}/cobrar", headers=headers(cantina))
    assert r.status_code == 400 and "mostrador" in r.json()["detail"]


@pytest.mark.parametrize("metodo,palabra", [
    ("efectivo", "plata"),
    ("qr", "QR"),
    ("tarjeta", "posnet"),
    ("transferencia", "transferencia"),
])
def test_cancelar_avisa_que_hay_que_devolver(client, db, carta, cantina, metodo, palabra):
    p = vender(client, cantina, db, metodo).json()
    r = client.patch(f"/api/panel/pedidos/{p['id']}/estado", json={"estado": "cancelado"}, headers=headers(cantina))
    assert r.status_code == 200, r.text  # la cantina puede (no es MP online)
    assert palabra in r.json()["aviso"]


def test_cancelar_algo_sin_cobrar_no_avisa(client, db, carta, cantina):
    p = hacer_pedido(client, db)  # efectivo de la tienda, sin cobrar
    r = client.patch(f"/api/panel/pedidos/{id_de(db, p['codigo'])}/estado", json={"estado": "cancelado"}, headers=headers(cantina))
    assert r.status_code == 200 and r.json()["aviso"] is None


def test_el_resumen_suma_el_mostrador(client, db, carta, cantina):
    hacer_pedido(client, db)  # efectivo sin cobrar
    vender(client, cantina, db, "qr")
    r = client.get("/api/panel/resumen", headers=headers(cantina)).json()
    assert r["pedidos"] == 2 and r["vendido"] == 20000 and r["efectivo_a_cobrar"] == 20000


# ---------- caja por canal y por medio de pago ----------


@pytest.fixture
def jueves_con_mostrador(db):
    # App: MP 20.000, efectivo cobrado 12.500 (take away), efectivo sin cobrar 9.000
    pedido(db, hora(5, 20, 15), E.recibido, M.mercadopago, EP.aprobado)
    pedido(db, hora(5, 21, 40), E.entregado, M.efectivo, EP.aprobado, Modo.take_away, (("Clásica", 12500, 1),))
    pedido(db, hora(5, 21, 50), E.listo, M.efectivo, EP.pendiente, items=(("Papas Fritas", 9000, 1),))
    # Mostrador: efectivo 4.000, QR 9.000, tarjeta 2 × 12.500, transferencia 19.000 y uno cancelado
    pedido(db, hora(5, 20, 30), E.entregado, M.efectivo, EP.aprobado, Modo.mostrador, (("Super Pancho", 4000, 1),))
    pedido(db, hora(5, 20, 45), E.entregado, M.qr, EP.aprobado, Modo.mostrador, (("Papas Fritas", 9000, 1),))
    pedido(db, hora(5, 21, 0), E.listo, M.tarjeta, EP.aprobado, Modo.mostrador, (("Clásica", 12500, 2),))
    pedido(db, hora(5, 22, 0), E.recibido, M.transferencia, EP.aprobado, Modo.mostrador, (("Lomo Clásico", 19000, 1),))
    pedido(db, hora(5, 22, 30), E.cancelado, M.tarjeta, EP.aprobado, Modo.mostrador, (("Especial", 16000, 1),))


def test_caja_por_medio_de_pago(client, admin, jueves_con_mostrador):
    c = caja(client, admin, "2026-11-05").json()
    assert c["pedidos"] == 7
    assert (c["mercadopago"], c["efectivo_cobrado"], c["qr"], c["tarjeta"], c["transferencia"]) == (20000, 16500, 9000, 25000, 19000)
    assert c["vendido"] == 89500  # todo lo cobrado
    assert c["efectivo_a_cobrar"] == 9000
    assert c["cancelados"] == 1

    metodos = {m["metodo"]: (m["pedidos"], m["total"]) for m in c["por_metodo"]}
    assert metodos == {
        "mercadopago": (1, 20000),
        "efectivo": (2, 16500),  # el sin cobrar no está
        "qr": (1, 9000),
        "tarjeta": (1, 25000),  # el cancelado no cuenta
        "transferencia": (1, 19000),
    }


def test_caja_por_canal(client, admin, jueves_con_mostrador):
    c = caja(client, admin, "2026-11-05").json()
    canales = {x["canal"]: x for x in c["por_canal"]}
    assert canales["app"] == {"canal": "app", "pedidos": 3, "total": 41500, "vendido": 32500}
    assert canales["mostrador"] == {"canal": "mostrador", "pedidos": 4, "total": 57000, "vendido": 57000}
    assert (c["pedidos_app"], c["pedidos_mostrador"], c["vendido_app"], c["vendido_mostrador"]) == (3, 4, 32500, 57000)
    modos = {m["modo"]: m["pedidos"] for m in c["por_modo"]}
    assert modos == {"comer_adentro": 2, "take_away": 1, "mostrador": 4}


def test_historial_con_mostrador(client, admin, jueves_con_mostrador):
    h = hist(client, admin, desde="2026-11-05", hasta="2026-11-05").json()
    assert h["totales"]["vendido"] == 89500
    assert h["totales"]["tarjeta"] == 25000 and h["totales"]["vendido_mostrador"] == 57000
    assert h["dias"][0]["pedidos_mostrador"] == 4


def test_caja_vacia_tiene_todo_en_cero(client, admin):
    c = caja(client, admin, "2026-11-05").json()
    assert c["vendido"] == 0 and c["qr"] == 0
    assert [x["canal"] for x in c["por_canal"]] == ["app", "mostrador"]
    assert len(c["por_metodo"]) == 5


# ---------- migración ----------


def alembic_en() -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    return cfg


def test_migracion_ida_y_vuelta_con_ventas(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'b.db').as_posix()}"
    monkeypatch.setattr(settings, "database_url", url)
    cfg = alembic_en()
    command.upgrade(cfg, "e3b8d5c2a9f0")
    motor = create_engine(url)
    inserto = (
        "INSERT INTO pedidos (codigo, numero, modo, nombre, apellido, telefono, metodo_pago, estado_pago, estado, total, created_at, updated_at) "
        "VALUES (:c, 1, :modo, '', '', '', :metodo, 'aprobado', 'recibido', 100, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
    )
    with motor.begin() as con:
        con.execute(text(inserto), {"c": "a" * 32, "modo": "mostrador", "metodo": "transferencia"})
        con.execute(text(inserto), {"c": "b" * 32, "modo": "take_away", "metodo": "mercadopago"})

    # Al volver atrás, lo nuevo pasa a take away y efectivo (no se pierde la venta)
    command.downgrade(cfg, "c7e2f9a4d1b6")
    with motor.connect() as con:
        filas = con.execute(text("SELECT codigo, modo, metodo_pago FROM pedidos ORDER BY codigo")).all()
    assert filas == [("a" * 32, "take_away", "efectivo"), ("b" * 32, "take_away", "mercadopago")]

    command.upgrade(cfg, "head")
    motor.dispose()
