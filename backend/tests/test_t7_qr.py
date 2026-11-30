"""Tarea 7 · 4: el QR de las canchas usa FRONTEND_URL (viene en /api/panel/ajustes)."""
from app.config import settings
from tests.conftest import headers


def test_ajustes_trae_la_url_de_la_tienda(client, admin):
    r = client.get("/api/panel/ajustes", headers=headers(admin))
    assert r.status_code == 200
    assert r.json()["frontend_url"] == settings.frontend_url


def test_la_url_cambia_con_la_config(client, admin, monkeypatch):
    monkeypatch.setattr(settings, "frontend_url", "https://brutofood.com.ar")
    assert client.get("/api/panel/ajustes", headers=headers(admin)).json()["frontend_url"] == "https://brutofood.com.ar"


def test_sin_login_no(client):
    assert client.get("/api/panel/ajustes").status_code == 401
