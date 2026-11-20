"""Cambios de Renzo, paso 1: lista de apps de delivery en vez de un solo link (la migración)."""
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from app.config import settings

BACKEND = Path(__file__).resolve().parent.parent

# La API de las apps cambió en la tarea 4 (una por una, con prender/apagar):
# esos tests están en test_t4_delivery.py. Acá quedan los de la migración vieja


# ---------- la migración pasa el link que había ----------


def alembic_en(url: str) -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    return cfg


def test_migracion_pasa_el_link_de_pedidosya(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'vieja.db').as_posix()}"
    monkeypatch.setattr(settings, "database_url", url)
    cfg = alembic_en(url)
    motor = create_engine(url)

    # Una base como la de antes, con el link cargado
    command.upgrade(cfg, "a1c4e9d2b7f3")
    with motor.begin() as con:
        con.execute(text("UPDATE configuracion SET link_pedidosya = 'https://pedidosya.com.ar/bruto' WHERE id = 1"))

    command.upgrade(cfg, "c7e2f9a4d1b6")
    with motor.connect() as con:
        filas = con.execute(text("SELECT nombre, link, orden FROM apps_delivery")).all()
    assert filas == [("PedidosYa", "https://pedidosya.com.ar/bruto", 0)]

    # Y al volver atrás el link vuelve a la configuración
    command.downgrade(cfg, "a1c4e9d2b7f3")
    with motor.connect() as con:
        assert con.execute(text("SELECT link_pedidosya FROM configuracion")).scalar() == "https://pedidosya.com.ar/bruto"
    motor.dispose()


def test_migracion_sin_link_no_crea_apps(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'vieja.db').as_posix()}"
    monkeypatch.setattr(settings, "database_url", url)
    cfg = alembic_en(url)
    command.upgrade(cfg, "c7e2f9a4d1b6")
    motor = create_engine(url)
    with motor.connect() as con:
        assert con.execute(text("SELECT count(*) FROM apps_delivery")).scalar() == 0
    motor.dispose()
