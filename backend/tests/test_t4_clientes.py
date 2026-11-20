"""Tarea 4, paso 5: teléfono argentino normalizado y tabla de clientes."""
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, select, text

from app.config import settings
from app.models import Cliente
from app.telefono import normalizar
from tests.conftest import datos_pedido, hacer_pedido, headers, id_de

BACKEND = Path(__file__).resolve().parent.parent


# ---------- teléfono ----------


@pytest.mark.parametrize("texto", [
    "2615550142",
    "261 555-0142",
    "(261) 555 0142",
    "+54 9 261 555 0142",
    "+5492615550142",
    "54 261 555 0142",
    "0261 555 0142",
    "0261 15 555 0142",
    "261 15 555 0142",
    "+54 9 261 15 555 0142",
    "9 261 555 0142",
])
def test_formatos_de_mendoza(texto):
    assert normalizar(texto) == "2615550142"


@pytest.mark.parametrize("texto, esperado", [
    ("011 15 4444 5555", "1144445555"),  # Buenos Aires, área de 2
    ("+54 9 11 4444-5555", "1144445555"),
    ("02627 15 42 1234", "2627421234"),  # San Rafael, área de 4
    ("0351 15 444 5555", "3514445555"),  # Córdoba
])
def test_otras_areas(texto, esperado):
    assert normalizar(texto) == esperado


@pytest.mark.parametrize("texto", [
    "", "abc", "123", "555 0142",  # sin característica
    "15 555 0142",  # el 15 sin área
    "26155501420",  # 11 dígitos
    "+1 415 555 0142",  # de afuera
    "4615550142",  # área que no existe (arranca con 4)
    "1" * 20,
])
def test_no_validos(texto):
    with pytest.raises(ValueError):
        normalizar(texto)


def test_el_pedido_guarda_los_10_digitos(client, db, carta):
    from app.models import Pedido

    p = hacer_pedido(client, db, telefono="0261 15 555-0142")
    assert db.get(Pedido, id_de(db, p["codigo"])).telefono == "2615550142"


def test_error_claro(client, db, carta):
    r = client.post("/api/tienda/pedidos", json=datos_pedido(db, telefono="555 0142"))
    assert r.status_code == 422
    assert "característica" in r.json()["detail"][0]["msg"]


# ---------- clientes ----------


def cliente(db, tel="2615550142") -> Cliente | None:
    db.expire_all()
    return db.scalar(select(Cliente).where(Cliente.telefono == tel))


def test_efectivo_suma_recien_al_cobrar(client, db, carta, cantina):
    p = hacer_pedido(client, db)
    assert cliente(db) is None  # pedido hecho pero sin cobrar: no suma
    client.post(f"/api/panel/pedidos/{id_de(db, p['codigo'])}/cobrar", headers=headers(cantina))
    c = cliente(db)
    assert c.cantidad_pedidos == 1 and c.total_gastado == 20000
    assert c.nombre == "Juan" and c.apellido == "Pérez"
    assert c.primer_pedido_at is not None and c.primer_pedido_at == c.ultimo_pedido_at


def test_cobrar_y_entregar_tambien_suma(client, db, carta, cantina):
    p = hacer_pedido(client, db)
    pid = id_de(db, p["codigo"])
    for estado in ("en_preparacion", "listo"):
        client.patch(f"/api/panel/pedidos/{pid}/estado", json={"estado": estado}, headers=headers(cantina))
    client.post(f"/api/panel/pedidos/{pid}/cobrar-y-entregar", headers=headers(cantina))
    assert cliente(db).cantidad_pedidos == 1


def test_mp_suma_al_aprobarse(client, db, carta, mp):
    p = hacer_pedido(client, db, metodo_pago="mercadopago")
    assert cliente(db) is None
    mp.agregar_pago(2001, p["codigo"], p["total"])
    client.post(f"/api/pagos/{p['codigo']}/verificar")
    assert cliente(db).total_gastado == 20000
    # MP avisa dos veces: no suma doble
    client.post(f"/api/pagos/{p['codigo']}/verificar")
    assert cliente(db).cantidad_pedidos == 1


def test_varios_pedidos_mismo_telefono_escrito_distinto(client, db, carta, cantina):
    for tel, nombre in (("261 555 0142", "Juan"), ("+54 9 261 15 555 0142", "Juancito")):
        p = hacer_pedido(client, db, telefono=tel, nombre=nombre)
        client.post(f"/api/panel/pedidos/{id_de(db, p['codigo'])}/cobrar", headers=headers(cantina))
    c = cliente(db)
    assert c.cantidad_pedidos == 2 and c.total_gastado == 40000
    assert c.nombre == "Juancito"  # el del último
    assert c.ultimo_pedido_at >= c.primer_pedido_at
    assert db.query(Cliente).count() == 1


def test_cancelar_un_pagado_lo_resta(client, db, carta, cantina, admin):
    pedidos = []
    for _ in range(2):
        p = hacer_pedido(client, db)
        pid = id_de(db, p["codigo"])
        client.post(f"/api/panel/pedidos/{pid}/cobrar", headers=headers(cantina))
        pedidos.append(pid)
    assert cliente(db).cantidad_pedidos == 2
    client.patch(f"/api/panel/pedidos/{pedidos[1]}/estado", json={"estado": "cancelado"}, headers=headers(admin))
    c = cliente(db)
    assert c.cantidad_pedidos == 1 and c.total_gastado == 20000


def test_cancelar_sin_pagar_no_crea_nada(client, db, carta, cantina):
    p = hacer_pedido(client, db)
    client.patch(f"/api/panel/pedidos/{id_de(db, p['codigo'])}/estado", json={"estado": "cancelado"}, headers=headers(cantina))
    assert cliente(db) is None


def test_mostrador_no_cuenta(client, db, carta, cantina):
    venta = {"items": datos_pedido(db)["items"], "metodo_pago": "efectivo"}
    assert client.post("/api/panel/mostrador", json=venta, headers=headers(cantina)).status_code == 201
    assert db.query(Cliente).count() == 0


# ---------- migración ----------


def test_migracion_arma_el_historial(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'vieja.db').as_posix()}"
    monkeypatch.setattr(settings, "database_url", url)
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    motor = create_engine(url)

    command.upgrade(cfg, "a4d2e8f1c6b3")
    insertar = (
        "INSERT INTO pedidos (codigo, numero, modo, nombre, apellido, telefono, metodo_pago, estado_pago, estado, total, created_at, updated_at) "
        "VALUES (:c, :n, :modo, :nom, 'Pérez', :tel, 'efectivo', :pago, :estado, :total, :cuando, :cuando)"
    )
    filas = [
        ("a1", 1, "take_away", "Juan", "5492615550142", "aprobado", "entregado", 10000, "2026-11-01 22:00:00"),
        ("a2", 2, "comer_adentro", "Juancito", "02615550142", "aprobado", "entregado", 15000, "2026-11-02 22:00:00"),
        ("a3", 3, "take_away", "Juan", "2615550142", "pendiente", "recibido", 9000, "2026-11-03 22:00:00"),  # sin cobrar
        ("a4", 4, "take_away", "Juan", "2615550142", "aprobado", "cancelado", 9000, "2026-11-03 23:00:00"),  # cancelado
        ("a5", 5, "mostrador", "Lucas", "", "aprobado", "entregado", 5000, "2026-11-03 23:30:00"),  # mostrador
        ("a6", 6, "take_away", "Ana", "123", "aprobado", "entregado", 7000, "2026-11-03 23:40:00"),  # teléfono raro
    ]
    with motor.begin() as con:
        for c, n, modo, nom, tel, pago, estado, total, cuando in filas:
            con.execute(text(insertar), dict(c=c, n=n, modo=modo, nom=nom, tel=tel, pago=pago, estado=estado, total=total, cuando=cuando))

    command.upgrade(cfg, "b7c1d9e4a2f5")
    with motor.connect() as con:
        res = con.execute(text("SELECT telefono, nombre, total_gastado, cantidad_pedidos FROM clientes")).all()
    assert [tuple(r) for r in res] == [("2615550142", "Juancito", 25000, 2)]

    command.downgrade(cfg, "a4d2e8f1c6b3")
    motor.dispose()
