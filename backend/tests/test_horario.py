"""Horario de la cantina por turnos (tarea 4, paso 8) y la configuración."""
from datetime import datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from app.config import settings
from app.models import Turno
from app.models.config import MENSAJE_CERRADO, MENSAJE_PAUSADO
from app.services import config as srv
from tests.conftest import datos_pedido, headers

MZA = ZoneInfo("America/Argentina/Mendoza")
BACKEND = Path(__file__).resolve().parent.parent

# El 2 de noviembre de 2026 es lunes
LUNES = 2
MARTES = 3
DOMINGO = 8


def cuando(dia, hora, minuto=0):
    return datetime(2026, 11, dia, hora, minuto, tzinfo=MZA)


@pytest.fixture
def horario_inicial(db):
    # Lo mismo que deja la migración: un turno por día de 18:00 a 00:30
    for dia in range(7):
        db.add(Turno(dia_semana=dia, abre=time(18), cierra=time(0, 30)))
    db.commit()


def turnos_del(db, dia, *pares):
    db.query(Turno).filter_by(dia_semana=dia).delete()
    for abre, cierra in pares:
        db.add(Turno(dia_semana=dia, abre=abre, cierra=cierra))
    db.commit()


def mover_reloj(monkeypatch, momento):
    monkeypatch.setattr(srv, "ahora_local", lambda: momento)


# ---------- ¿está abierto? ----------


@pytest.mark.parametrize("dia,hora,minuto,abierto", [
    (LUNES, 17, 59, False),
    (LUNES, 18, 0, True),
    (LUNES, 23, 59, True),
    (MARTES, 0, 15, True),   # martes 00:15, sigue el turno del lunes
    (MARTES, 0, 30, False),  # martes 00:30, cerró
    (MARTES, 12, 0, False),
])
def test_turno_que_pasa_la_medianoche(db, horario_inicial, dia, hora, minuto, abierto):
    assert srv.esta_en_horario(db, cuando(dia, hora, minuto)) is abierto


def test_dos_turnos_el_mismo_dia(db, horario_inicial):
    # Martes de 12:00 a 16:00 y de 20:00 a 00:30
    turnos_del(db, 1, (time(12), time(16)), (time(20), time(0, 30)))
    assert srv.esta_en_horario(db, cuando(MARTES, 11, 59)) is False
    assert srv.esta_en_horario(db, cuando(MARTES, 12)) is True
    assert srv.esta_en_horario(db, cuando(MARTES, 15, 59)) is True
    assert srv.esta_en_horario(db, cuando(MARTES, 16)) is False
    assert srv.esta_en_horario(db, cuando(MARTES, 18)) is False  # el martes ya no abre a las 18
    assert srv.esta_en_horario(db, cuando(MARTES, 20)) is True
    assert srv.esta_en_horario(db, cuando(MARTES + 1, 0, 20)) is True  # miércoles 00:20, del martes


def test_dia_sin_turnos(db, horario_inicial):
    turnos_del(db, 0)  # el lunes no abre
    assert srv.esta_en_horario(db, cuando(LUNES, 20)) is False
    # Martes 00:15 era del turno del lunes, que no está
    assert srv.esta_en_horario(db, cuando(MARTES, 0, 15)) is False
    assert srv.esta_en_horario(db, cuando(MARTES, 20)) is True


def test_mira_el_turno_de_ayer_que_cruza(db, horario_inicial):
    # Domingo 12:00 a 16:00 (no cruza): el lunes 00:15 está cerrado
    turnos_del(db, 6, (time(12), time(16)))
    assert srv.esta_en_horario(db, cuando(DOMINGO, 13)) is True
    assert srv.esta_en_horario(db, cuando(DOMINGO + 1, 0, 15)) is False
    # Sábado 18:00 a 06:00: el domingo a las 05:59 sigue abierto
    turnos_del(db, 5, (time(18), time(6)))
    assert srv.esta_en_horario(db, cuando(DOMINGO, 5, 59)) is True
    assert srv.esta_en_horario(db, cuando(DOMINGO, 6)) is False


def test_usa_la_zona_horaria_de_mendoza(db, horario_inicial):
    # 21:00 UTC = 18:00 en Mendoza
    assert srv.esta_en_horario(db, datetime(2026, 11, LUNES, 21, 0, tzinfo=ZoneInfo("UTC"))) is True
    assert srv.esta_en_horario(db, datetime(2026, 11, LUNES, 20, 59, tzinfo=ZoneInfo("UTC"))) is False


def test_sin_ningun_turno_esta_abierto(db):
    assert srv.esta_en_horario(db, cuando(LUNES, 9)) is True


# ---------- estado público ----------


def test_estado_abierto(client, db, horario_inicial, monkeypatch):
    mover_reloj(monkeypatch, cuando(LUNES, 20))
    r = client.get("/api/tienda/estado")
    assert r.status_code == 200
    e = r.json()
    assert e["abierto"] is True and e["pausado"] is False and e["acepta_pedidos"] is True and e["mensaje"] is None
    assert e["cierra_a"] == "00:30:00"
    assert e["turnos_hoy"] == [{"dia_semana": 0, "abre": "18:00:00", "cierra": "00:30:00"}]
    assert e["proxima_apertura"] is None


def test_abierto_pasada_la_medianoche_cierra_a(client, db, horario_inicial, monkeypatch):
    mover_reloj(monkeypatch, cuando(MARTES, 0, 10))
    assert client.get("/api/tienda/estado").json()["cierra_a"] == "00:30:00"


def test_cerrado_abre_hoy(client, db, horario_inicial, monkeypatch):
    turnos_del(db, 0, (time(12), time(16)), (time(20), time(0, 30)))
    mover_reloj(monkeypatch, cuando(LUNES, 17))
    e = client.get("/api/tienda/estado").json()
    assert e["abierto"] is False and e["acepta_pedidos"] is False and e["cierra_a"] is None
    assert e["mensaje"] == "Ahora estamos cerrados. Abrimos hoy a las 20:00"
    assert e["proxima_apertura"] == {"cuando": "hoy", "hora": "20:00:00", "dia_semana": 0}


def test_cerrado_abre_manana(client, db, horario_inicial, monkeypatch):
    turnos_del(db, 1, (time(12), time(16)))  # martes al mediodía
    mover_reloj(monkeypatch, cuando(LUNES, 10))  # el lunes abre 18:00: es hoy
    assert client.get("/api/tienda/estado").json()["mensaje"] == "Ahora estamos cerrados. Abrimos hoy a las 18:00"
    mover_reloj(monkeypatch, cuando(MARTES, 1))  # madrugada del martes: abre hoy (martes) 12:00
    assert client.get("/api/tienda/estado").json()["mensaje"] == "Ahora estamos cerrados. Abrimos hoy a las 12:00"
    turnos_del(db, 2, (time(13), time(15)))
    mover_reloj(monkeypatch, cuando(MARTES, 17))
    assert client.get("/api/tienda/estado").json()["mensaje"] == "Ahora estamos cerrados. Abrimos mañana a las 13:00"


def test_cerrado_abre_otro_dia(client, db, monkeypatch):
    db.add(Turno(dia_semana=3, abre=time(20), cierra=time(23)))  # solo los jueves
    db.commit()
    mover_reloj(monkeypatch, cuando(LUNES, 10))
    assert client.get("/api/tienda/estado").json()["mensaje"] == "Ahora estamos cerrados. Abrimos el jueves a las 20:00"
    # El jueves a las 23:30: la próxima es el jueves que viene
    mover_reloj(monkeypatch, cuando(5, 23, 30))
    assert client.get("/api/tienda/estado").json()["mensaje"] == "Ahora estamos cerrados. Abrimos el jueves a las 20:00"


def test_estado_pausado_pisa_todo(client, db, admin, horario_inicial, monkeypatch):
    mover_reloj(monkeypatch, cuando(LUNES, 20))
    client.patch("/api/config", json={"pedidos_pausados": True}, headers=headers(admin))
    r = client.get("/api/tienda/estado").json()
    assert r["abierto"] is True and r["pausado"] is True and r["acepta_pedidos"] is False
    assert r["mensaje"] == MENSAJE_PAUSADO


def test_cerrado_no_acepta_pedidos(client, db, carta, horario_inicial, monkeypatch):
    mover_reloj(monkeypatch, cuando(LUNES, 10))
    r = client.post("/api/tienda/pedidos", json=datos_pedido(db))
    assert r.status_code == 400
    assert r.json()["detail"] == "Ahora estamos cerrados. Abrimos hoy a las 18:00"


def test_pausado_no_acepta_pedidos(client, db, admin, carta, horario_inicial, monkeypatch):
    mover_reloj(monkeypatch, cuando(LUNES, 20))
    client.patch("/api/config", json={"pedidos_pausados": True}, headers=headers(admin))
    r = client.post("/api/tienda/pedidos", json=datos_pedido(db))
    assert r.status_code == 400
    assert r.json()["detail"] == MENSAJE_PAUSADO


def test_abierto_pasada_la_medianoche_acepta(client, db, carta, horario_inicial, monkeypatch):
    mover_reloj(monkeypatch, cuando(MARTES, 0, 10))
    assert client.post("/api/tienda/pedidos", json=datos_pedido(db)).status_code == 201


# ---------- configuración (solo admin) ----------


def test_config_solo_admin(client, cantina, cocina):
    for u in (cantina, cocina):
        assert client.get("/api/config", headers=headers(u)).status_code == 403
        assert client.patch("/api/config", json={"pedidos_pausados": True}, headers=headers(u)).status_code == 403


def test_ver_y_editar_config(client, admin, horario_inicial):
    h = headers(admin)
    r = client.get("/api/config", headers=h).json()
    assert r["pedidos_pausados"] is False and len(r["turnos"]) == 7
    assert r["mensaje_cerrado"] == MENSAJE_CERRADO

    r = client.patch("/api/config", json={"mensaje_cerrado": "Cerrado, volvé a la noche"}, headers=h).json()
    assert r["mensaje_cerrado"] == "Cerrado, volvé a la noche"
    # Mandar null no borra nada
    r = client.patch("/api/config", json={"mensaje_cerrado": None}, headers=h).json()
    assert r["mensaje_cerrado"] == "Cerrado, volvé a la noche"


def t(dia, abre, cierra):
    return {"dia_semana": dia, "abre": abre, "cierra": cierra}


def cargar(client, admin, turnos):
    return client.put("/api/config/turnos", json={"turnos": turnos}, headers=headers(admin))


def test_cambiar_turnos(client, db, admin, horario_inicial, monkeypatch):
    # El lunes no abre; el martes dos turnos; el resto de 19 a 01
    semana = [t(1, "12:00", "16:00"), t(1, "20:00", "00:30")] + [t(d, "19:00", "01:00") for d in range(2, 7)]
    r = cargar(client, admin, semana)
    assert r.status_code == 200, r.text
    lista = r.json()["turnos"]
    assert len(lista) == 7 and [x["dia_semana"] for x in lista[:2]] == [1, 1]
    assert lista[0]["abre"] == "12:00:00"

    mover_reloj(monkeypatch, cuando(MARTES, 0, 45))  # martes 00:45, el lunes no abrió
    assert client.get("/api/tienda/estado").json()["abierto"] is False
    mover_reloj(monkeypatch, cuando(MARTES, 14))
    assert client.get("/api/tienda/estado").json()["abierto"] is True
    mover_reloj(monkeypatch, cuando(MARTES + 2, 0, 45))  # jueves 00:45, turno del miércoles hasta la 01:00
    assert client.get("/api/tienda/estado").json()["abierto"] is True


def test_semana_sin_turnos(client, admin, horario_inicial):
    r = cargar(client, admin, [])
    assert r.status_code == 200 and r.json()["turnos"] == []


def test_se_ordenan_y_sin_segundos(client, admin):
    r = cargar(client, admin, [t(2, "20:00:59", "23:00"), t(2, "12:00", "15:00"), t(0, "18:00", "00:30")])
    assert [(x["dia_semana"], x["abre"]) for x in r.json()["turnos"]] == [(0, "18:00:00"), (2, "12:00:00"), (2, "20:00:00")]


@pytest.mark.parametrize("turnos", [
    [t(0, "18:00", "18:00")],  # abre y cierra igual
    [t(0, "12:00", "16:00"), t(0, "15:00", "20:00")],  # se pisan
    [t(0, "20:00", "02:00"), t(0, "21:00", "22:00")],  # el segundo queda adentro del primero
    [t(0, "12:00", "16:00"), t(0, "12:00", "16:00")],  # repetido
    [t(0, "20:00", "06:30")],  # termina después de las 6 del día siguiente
    [t(0, "05:00", "08:00")],  # arranca en la madrugada (es del día anterior)
    [t(7, "18:00", "23:00")],  # día que no existe
    [t(0, f"{6 + i * 3:02d}:00", f"{7 + i * 3:02d}:00") for i in range(6)],  # 6 turnos el mismo día
])
def test_turnos_mal_armados(client, admin, horario_inicial, turnos):
    r = cargar(client, admin, turnos)
    assert r.status_code == 422
    # No quedó nada a medias
    assert len(client.get("/api/config", headers=headers(admin)).json()["turnos"]) == 7


def test_mensaje_de_turnos_que_se_pisan(client, admin):
    r = cargar(client, admin, [t(1, "12:00", "16:00"), t(1, "15:00", "20:00")])
    assert "El martes se pisan los turnos de 12:00 a 16:00 y de 15:00 a 20:00" in r.text


def test_puede_terminar_justo_a_las_6(client, admin):
    assert cargar(client, admin, [t(5, "20:00", "06:00")]).status_code == 200


def test_turnos_que_se_tocan_van(client, admin):
    assert cargar(client, admin, [t(1, "12:00", "16:00"), t(1, "16:00", "20:00")]).status_code == 200


def test_turnos_solo_admin(client, cantina):
    assert cargar(client, cantina, []).status_code == 403


def test_cambiar_turnos_avisa(client, admin, cantina):
    from tests.test_ws import ws_panel

    with ws_panel(client, cantina) as ws:
        cargar(client, admin, [t(0, "18:00", "00:30")])
        assert ws.receive_json() == {"evento": "config_actualizada"}


# ---------- migración ----------


def alembic_en() -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    return cfg


def test_migracion_pasa_el_horario_a_turnos(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'vieja.db').as_posix()}"
    monkeypatch.setattr(settings, "database_url", url)
    cfg = alembic_en()
    motor = create_engine(url)
    command.upgrade(cfg, "c3f8a1d6e9b4")
    with motor.begin() as con:
        # Renzo había puesto que el lunes no abre y el domingo de 12 a 16
        con.execute(text("UPDATE horarios SET abierto = 0 WHERE dia_semana = 0"))
        con.execute(text("UPDATE horarios SET abre = '12:00:00', cierra = '16:00:00' WHERE dia_semana = 6"))

    command.upgrade(cfg, "d5a9c2f7b1e8")
    with motor.connect() as con:
        filas = [tuple(f) for f in con.execute(text("SELECT dia_semana, abre, cierra FROM turnos ORDER BY dia_semana"))]
    assert [f[0] for f in filas] == [1, 2, 3, 4, 5, 6]
    assert filas[0][1].startswith("18:00") and filas[0][2].startswith("00:30")
    assert filas[-1][1].startswith("12:00")

    command.downgrade(cfg, "c3f8a1d6e9b4")
    with motor.connect() as con:
        viejos = [tuple(f) for f in con.execute(text("SELECT dia_semana, abierto, abre FROM horarios ORDER BY dia_semana"))]
    assert viejos[0][:2] == (0, 0) and viejos[1][:2] == (1, 1) and viejos[6][2].startswith("12:00")
    motor.dispose()


def test_migracion_de_cero_carga_18_a_0030(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'nueva.db').as_posix()}"
    monkeypatch.setattr(settings, "database_url", url)
    command.upgrade(alembic_en(), "d5a9c2f7b1e8")
    motor = create_engine(url)
    with motor.connect() as con:
        filas = [tuple(f) for f in con.execute(text("SELECT dia_semana, abre, cierra FROM turnos ORDER BY dia_semana"))]
    assert [f[0] for f in filas] == list(range(7))
    assert all(f[1].startswith("18:00") and f[2].startswith("00:30") for f in filas)
    motor.dispose()
