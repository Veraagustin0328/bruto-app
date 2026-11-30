"""Tarea 7 · 1: pedidos que quedaron colgados de una jornada a otra.

Antes, a las 6 AM los activos de ayer desaparecían del panel y de /cocina.
Ahora siguen apareciendo (marcados de_dias_anteriores) hasta que alguien los cierre.
"""
from datetime import datetime, timedelta, timezone

from app.models import EstadoPedido, Pedido
from app.services import vencidos
from app.services.pedidos import inicio_jornada
from tests.conftest import hacer_pedido, headers, id_de


def de_ayer(db, codigo, horas_antes_del_corte=3):
    # Lo mando a la jornada anterior (anoche, antes de las 6 AM de hoy)
    p = db.get(Pedido, id_de(db, codigo))
    p.created_at = inicio_jornada() - timedelta(hours=horas_antes_del_corte)
    db.commit()
    return p.id


def lista(client, usuario, todos=False):
    r = client.get("/api/panel/pedidos" + ("?todos=true" if todos else ""), headers=headers(usuario))
    assert r.status_code == 200, r.text
    return r.json()


def test_el_panel_muestra_los_activos_de_ayer(client, db, carta, cantina):
    viejo = hacer_pedido(client, db)
    pid = de_ayer(db, viejo["codigo"])
    nuevo = hacer_pedido(client, db)

    pedidos = {p["id"]: p for p in lista(client, cantina)}
    assert pid in pedidos
    assert pedidos[pid]["de_dias_anteriores"] is True
    assert pedidos[id_de(db, nuevo["codigo"])]["de_dias_anteriores"] is False
    # La jornada del viejo es la de ayer
    assert pedidos[pid]["jornada"] < pedidos[id_de(db, nuevo["codigo"])]["jornada"]


def test_la_cocina_tambien_los_ve(client, db, carta, cocina):
    viejo = hacer_pedido(client, db)
    pid = de_ayer(db, viejo["codigo"])
    assert pid in [p["id"] for p in lista(client, cocina)]


def test_los_entregados_de_ayer_no_vuelven(client, db, carta, cantina):
    viejo = hacer_pedido(client, db)
    pid = de_ayer(db, viejo["codigo"])
    p = db.get(Pedido, pid)
    p.estado = EstadoPedido.entregado
    p.estado_pago = "aprobado"
    db.commit()
    assert pid not in [x["id"] for x in lista(client, cantina)]
    assert pid not in [x["id"] for x in lista(client, cantina, todos=True)]


def test_todos_trae_los_de_hoy_y_los_colgados(client, db, carta, cantina):
    viejo = hacer_pedido(client, db)
    pid = de_ayer(db, viejo["codigo"])
    hacer_pedido(client, db)
    ids = [x["id"] for x in lista(client, cantina, todos=True)]
    assert pid in ids and len(ids) == 2


def test_se_puede_cobrar_y_entregar_uno_de_ayer(client, db, carta, cantina):
    viejo = hacer_pedido(client, db)
    pid = de_ayer(db, viejo["codigo"])
    h = headers(cantina)
    assert client.patch(f"/api/panel/pedidos/{pid}/estado", json={"estado": "en_preparacion"}, headers=h).status_code == 200
    assert client.patch(f"/api/panel/pedidos/{pid}/estado", json={"estado": "listo"}, headers=h).status_code == 200
    r = client.post(f"/api/panel/pedidos/{pid}/cobrar-y-entregar", headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["estado"] == "entregado"
    assert pid not in [x["id"] for x in lista(client, cantina)]


def test_se_puede_cancelar_uno_de_ayer(client, db, carta, cantina):
    viejo = hacer_pedido(client, db)
    pid = de_ayer(db, viejo["codigo"])
    r = client.patch(f"/api/panel/pedidos/{pid}/estado", json={"estado": "cancelado"}, headers=headers(cantina))
    assert r.status_code == 200
    assert pid not in [x["id"] for x in lista(client, cantina)]


def test_resumen_cuenta_hoy_pero_el_efectivo_suma_lo_de_ayer(client, db, carta, cantina):
    viejo = hacer_pedido(client, db)  # $20.000 en efectivo sin cobrar, de ayer
    de_ayer(db, viejo["codigo"])
    hacer_pedido(client, db)  # otro de hoy, igual

    r = client.get("/api/panel/resumen", headers=headers(cantina)).json()
    assert r["pedidos"] == 1  # solo el de hoy
    assert r["vendido"] == 0
    assert r["efectivo_a_cobrar"] == 2 * viejo["total"]  # el de hoy + el que quedó de ayer
    assert r["de_dias_anteriores"] == 1


def test_lo_vendido_de_un_colgado_no_suma_hoy(client, db, carta, cantina):
    viejo = hacer_pedido(client, db)
    pid = de_ayer(db, viejo["codigo"])
    client.post(f"/api/panel/pedidos/{pid}/cobrar", headers=headers(cantina))
    r = client.get("/api/panel/resumen", headers=headers(cantina)).json()
    # Se cobró hoy pero es de la jornada de ayer: va en la caja de ayer
    assert r["vendido"] == 0 and r["efectivo_a_cobrar"] == 0
    assert r["de_dias_anteriores"] == 1  # sigue activo (falta entregarlo)


def test_caja_avisa_los_colgados(client, db, carta, cantina):
    viejo = hacer_pedido(client, db)
    pid = de_ayer(db, viejo["codigo"])
    c = client.get("/api/panel/caja", headers=headers(cantina)).json()
    assert [x["id"] for x in c["colgados"]] == [pid]
    assert c["colgados"][0]["numero"] == viejo["numero"]
    assert c["colgados"][0]["jornada"] < c["fecha"]


def test_caja_sin_colgados(client, db, carta, cantina):
    hacer_pedido(client, db)
    assert client.get("/api/panel/caja", headers=headers(cantina)).json()["colgados"] == []


# ---------- los de MP de más de 2 hs ----------


def envejecer(db, codigo, minutos):
    p = db.get(Pedido, id_de(db, codigo))
    p.created_at = datetime.now(timezone.utc) - timedelta(minutes=minutos)
    db.commit()
    return p.id


def estado(db, pid):
    db.expire_all()
    return db.get(Pedido, pid).estado


def test_mp_de_mas_de_2_hs_se_cancela_sin_token(client, db, carta):
    # Sin token de MP antes no se tocaba nunca: quedaba para siempre
    p = hacer_pedido(client, db, metodo_pago="mercadopago")
    pid = envejecer(db, p["codigo"], 121)
    assert vencidos.revisar_vencidos(db) == [(pid, "pedido_actualizado")]
    assert estado(db, pid) == EstadoPedido.cancelado


def test_mp_de_menos_de_2_hs_sin_token_no_se_toca(client, db, carta):
    p = hacer_pedido(client, db, metodo_pago="mercadopago")
    pid = envejecer(db, p["codigo"], 119)
    assert vencidos.revisar_vencidos(db) == []
    assert estado(db, pid) == EstadoPedido.pendiente_pago


def test_mp_de_mas_de_2_hs_se_cancela_aunque_mp_no_conteste(client, db, carta, mp):
    p = hacer_pedido(client, db, metodo_pago="mercadopago")
    pid = envejecer(db, p["codigo"], 125)
    mp.falla = True
    assert vencidos.revisar_vencidos(db) == [(pid, "pedido_actualizado")]
    assert estado(db, pid) == EstadoPedido.cancelado


def test_mp_de_mas_de_2_hs_pagado_entra_igual(client, db, carta, mp):
    # Si MP dice que se pagó, entra a la cocina (no se cancela)
    p = hacer_pedido(client, db, metodo_pago="mercadopago")
    pid = envejecer(db, p["codigo"], 125)
    mp.agregar_pago(901, p["codigo"], p["total"])
    assert vencidos.revisar_vencidos(db) == [(pid, "pedido_nuevo")]
    assert estado(db, pid) == EstadoPedido.recibido


def test_mp_de_mas_de_2_hs_no_cuenta_en_el_resumen(client, db, carta, cantina, monkeypatch):
    # Aunque la tarea de fondo todavía no haya pasado, no se cuenta como "esperando pago"
    p = hacer_pedido(client, db, metodo_pago="mercadopago")
    hacer_pedido(client, db, metodo_pago="mercadopago")
    envejecer(db, p["codigo"], 130)
    # Que el de 130 min siga en la jornada de hoy para este test
    monkeypatch.setattr("app.services.panel.inicio_jornada", lambda: datetime.now(timezone.utc) - timedelta(hours=5))
    r = client.get("/api/panel/resumen", headers=headers(cantina)).json()
    assert r["esperando_pago_mp"] == 1
