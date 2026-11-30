"""Tarea 7 · 6: pestaña Clientes (solo admin), buscador, orden y CSV."""
import csv
import io
from datetime import datetime, timezone

import pytest

from app.config import settings
from app.models import Cliente, Pedido
from tests.conftest import hacer_pedido, headers, id_de
from tests.test_renzo_mostrador import vender


@pytest.fixture(autouse=True)
def sin_limite_de_pedidos(monkeypatch):
    # Acá se hacen muchos pedidos seguidos desde la misma "IP" del test
    monkeypatch.setattr(settings, "limite_pedidos_por_ip", 100)
    monkeypatch.setattr(settings, "limite_activos_por_telefono", 100)


def cobrado(client, db, cantina, telefono, nombre="Juan", apellido="Pérez", veces=1):
    for _ in range(veces):
        p = hacer_pedido(client, db, telefono=telefono, nombre=nombre, apellido=apellido)
        assert client.post(f"/api/panel/pedidos/{id_de(db, p['codigo'])}/cobrar", headers=headers(cantina)).status_code == 200


def lista(client, admin, **params):
    r = client.get("/api/panel/clientes", params=params, headers=headers(admin))
    assert r.status_code == 200, r.text
    return r.json()


def test_trae_los_clientes_con_sus_numeros(client, db, carta, cantina, admin):
    cobrado(client, db, cantina, "2615550142", "Juan", "Pérez", veces=2)
    [c] = lista(client, admin)
    assert c["nombre"] == "Juan" and c["apellido"] == "Pérez"
    assert c["telefono"] == "2615550142"
    assert c["cantidad_pedidos"] == 2
    assert c["total_gastado"] == 40000
    assert c["ultimo_pedido_at"] is not None


def test_sin_pagar_no_aparece(client, db, carta, admin):
    hacer_pedido(client, db, telefono="2615550142")
    assert lista(client, admin) == []


def test_si_le_cancelaron_todo_no_aparece(client, db, carta, cantina, admin):
    cobrado(client, db, cantina, "2615550142")
    pid = db.query(Pedido.id).scalar()
    client.patch(f"/api/panel/pedidos/{pid}/estado", json={"estado": "cancelado"}, headers=headers(cantina))
    assert db.query(Cliente).count() == 1  # la fila queda, con 0 pedidos
    assert lista(client, admin) == []


def test_ordena_por_total_gastado(client, db, carta, cantina, admin):
    cobrado(client, db, cantina, "2615550001", "Ana", "Gómez", veces=1)
    cobrado(client, db, cantina, "2615550002", "Beto", "Ruiz", veces=3)
    cobrado(client, db, cantina, "2615550003", "Caro", "Díaz", veces=2)
    assert [c["nombre"] for c in lista(client, admin)] == ["Beto", "Caro", "Ana"]
    assert [c["nombre"] for c in lista(client, admin, orden="nombre")] == ["Ana", "Beto", "Caro"]
    assert [c["nombre"] for c in lista(client, admin, orden="pedidos")] == ["Beto", "Caro", "Ana"]


def test_ordena_por_ultimo_pedido(client, db, carta, cantina, admin):
    cobrado(client, db, cantina, "2615550001", "Ana", "Gómez")
    cobrado(client, db, cantina, "2615550002", "Beto", "Ruiz")
    ana = db.query(Cliente).filter_by(telefono="2615550001").one()
    ana.ultimo_pedido_at = datetime(2030, 1, 1, tzinfo=timezone.utc)
    db.commit()
    assert [c["nombre"] for c in lista(client, admin, orden="ultimo")] == ["Ana", "Beto"]


def test_orden_que_no_existe(client, admin):
    r = client.get("/api/panel/clientes", params={"orden": "precio"}, headers=headers(admin))
    assert r.status_code == 422


def test_busca_por_nombre_sin_tildes(client, db, carta, cantina, admin):
    cobrado(client, db, cantina, "2615550001", "Ana", "Gómez")
    cobrado(client, db, cantina, "2615550002", "Beto", "Ruiz")
    assert [c["nombre"] for c in lista(client, admin, buscar="gomez")] == ["Ana"]
    assert [c["nombre"] for c in lista(client, admin, buscar="ANA GÓ")] == ["Ana"]
    assert lista(client, admin, buscar="nadie") == []
    assert len(lista(client, admin, buscar="  ")) == 2


def test_busca_por_telefono_como_lo_escriban(client, db, carta, cantina, admin):
    cobrado(client, db, cantina, "2615550001", "Ana", "Gómez")
    cobrado(client, db, cantina, "2614449999", "Beto", "Ruiz")
    assert [c["nombre"] for c in lista(client, admin, buscar="555")] == ["Ana"]
    assert [c["nombre"] for c in lista(client, admin, buscar="261 444-9999")] == ["Beto"]
    assert [c["nombre"] for c in lista(client, admin, buscar="+54 9 261 444 9999")] == ["Beto"]
    # Dos dígitos solos no buscan por teléfono (traerían a todos)
    assert lista(client, admin, buscar="26") == []


def test_los_del_mostrador_con_telefono_tambien(client, db, carta, cantina, admin):
    vender(client, cantina, db, telefono="2615550142", nombre="Lucas")
    [c] = lista(client, admin)
    assert c["nombre"] == "Lucas" and c["cantidad_pedidos"] == 1


def test_solo_el_admin(client, db, carta, cantina, cocina):
    for u in (cantina, cocina):
        assert client.get("/api/panel/clientes", headers=headers(u)).status_code == 403
        assert client.get("/api/panel/clientes/csv", headers=headers(u)).status_code == 403
    assert client.get("/api/panel/clientes").status_code == 401


# ---------- CSV ----------


def leer_csv(r):
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"] and ".csv" in r.headers["content-disposition"]
    texto = r.content.decode("utf-8")
    assert texto.startswith("﻿")  # BOM: Excel lee bien las tildes
    return list(csv.reader(io.StringIO(texto[1:]), delimiter=";"))


def test_csv(client, db, carta, cantina, admin):
    cobrado(client, db, cantina, "2615550001", "Ana", "Gómez", veces=2)
    cobrado(client, db, cantina, "2615550002", "Beto", "Ruiz")
    filas = leer_csv(client.get("/api/panel/clientes/csv", headers=headers(admin)))
    assert filas[0] == ["Nombre", "Apellido", "Teléfono", "Pedidos", "Total gastado", "Primer pedido", "Último pedido"]
    assert filas[1][:5] == ["Ana", "Gómez", "2615550001", "2", "40000"]
    assert filas[2][:5] == ["Beto", "Ruiz", "2615550002", "1", "20000"]
    assert len(filas[1][5]) == len("26/11/2026 21:45")


def test_csv_respeta_el_buscador(client, db, carta, cantina, admin):
    cobrado(client, db, cantina, "2615550001", "Ana", "Gómez")
    cobrado(client, db, cantina, "2615550002", "Beto", "Ruiz")
    filas = leer_csv(client.get("/api/panel/clientes/csv", params={"buscar": "beto"}, headers=headers(admin)))
    assert [f[0] for f in filas[1:]] == ["Beto"]


def test_csv_con_centavos_y_punto_y_coma_en_el_nombre(client, db, admin):
    db.add(Cliente(telefono="2615550009", nombre="Ana; María", apellido='"La" Gómez', total_gastado=1234.5, cantidad_pedidos=1))
    db.commit()
    filas = leer_csv(client.get("/api/panel/clientes/csv", headers=headers(admin)))
    assert filas[1][:5] == ["Ana; María", '"La" Gómez', "2615550009", "1", "1234,50"]


def test_el_front_puede_leer_el_nombre_del_archivo(client, admin):
    r = client.get("/api/panel/clientes/csv", headers={**headers(admin), "Origin": "http://localhost:5173"})
    assert "content-disposition" in r.headers["access-control-expose-headers"].lower()


def test_csv_vacio(client, admin):
    filas = leer_csv(client.get("/api/panel/clientes/csv", headers=headers(admin)))
    assert len(filas) == 1
