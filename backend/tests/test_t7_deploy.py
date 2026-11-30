"""Tarea 7 · 3: lo que hace falta para el deploy (Render + Neon + Cloudflare Pages)."""
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, select

from app import database
from app.config import Settings
from app.models import Rol, Usuario
from app.security import verificar_password
from scripts import crear_admin

BACKEND = Path(__file__).resolve().parent.parent
RAIZ = BACKEND.parent
SECRETO_BUENO = "x" * 40


def config(**cambios) -> Settings:
    # Sin leer el .env de tu compu: solo lo que le paso
    datos = {"database_url": "sqlite://", "jwt_secret": SECRETO_BUENO, **cambios}
    return Settings(_env_file=None, **datos)


# ---------- /api/salud ----------


def test_salud_con_la_base_bien(client):
    r = client.get("/api/salud")
    assert r.status_code == 200
    assert r.json() == {"ok": True, "base": "ok"}


def test_salud_sin_base_da_503(client, monkeypatch):
    # Una base que no existe (puerto cerrado): el health check tiene que avisar
    rota = create_engine("postgresql+psycopg://x:x@127.0.0.1:1/x", connect_args={"connect_timeout": 1})
    monkeypatch.setattr(database, "engine", rota)
    r = client.get("/api/salud")
    assert r.status_code == 503
    assert r.json()["ok"] is False


# ---------- config de producción ----------


def test_en_produccion_no_arranca_con_el_secreto_de_ejemplo():
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        config(entorno="produccion", jwt_secret="cambiame-por-algo-largo-y-random")


def test_en_produccion_no_arranca_con_un_secreto_corto():
    with pytest.raises(ValidationError, match="al menos 32"):
        config(entorno="produccion", jwt_secret="a" * 31)


def test_en_produccion_arranca_con_un_secreto_largo():
    s = config(entorno="produccion", jwt_secret="a" * 32)
    assert s.es_produccion


def test_en_desarrollo_el_de_ejemplo_anda():
    # En tu compu no molesta (el .env viejo puede tener el de ejemplo)
    assert not config(jwt_secret="cambiame-por-algo-largo-y-random").es_produccion


def test_entorno_desconocido():
    with pytest.raises(ValidationError, match="ENTORNO"):
        config(entorno="prod")
    assert config(entorno=" Produccion ").es_produccion


def test_la_url_de_neon_queda_con_psycopg():
    neon = "postgresql://usuario:clave@ep-algo.us-east-1.aws.neon.tech/neondb?sslmode=require"
    assert config(database_url=neon).database_url == (
        "postgresql+psycopg://usuario:clave@ep-algo.us-east-1.aws.neon.tech/neondb?sslmode=require"
    )
    assert config(database_url="postgres://a:b@h/db").database_url == "postgresql+psycopg://a:b@h/db"
    # La de desarrollo no se toca
    local = "postgresql+psycopg://bruto:bruto@localhost:5433/bruto"
    assert config(database_url=local).database_url == local


def test_las_urls_sin_barra_final():
    s = config(frontend_url="https://brutofood.com.ar/", backend_url=" https://api.brutofood.com.ar/ ")
    assert s.frontend_url == "https://brutofood.com.ar"
    assert s.backend_url == "https://api.brutofood.com.ar"


# ---------- headers y CORS ----------


def test_headers_seguros(client):
    h = client.get("/api/tienda/estado").headers
    assert h["x-content-type-options"] == "nosniff"
    assert h["x-frame-options"] == "DENY"
    assert "strict-transport-security" not in h  # en desarrollo no (es http)


def test_cors_solo_para_el_front(client):
    bueno = client.get("/api/tienda/estado", headers={"Origin": "http://localhost:5173"})
    assert bueno.headers["access-control-allow-origin"] == "http://localhost:5173"
    malo = client.get("/api/tienda/estado", headers={"Origin": "https://otro-sitio.com"})
    assert "access-control-allow-origin" not in malo.headers


def test_en_desarrollo_hay_docs(client):
    assert client.get("/docs").status_code == 200


def test_en_produccion_no_hay_docs_y_va_hsts():
    # En otro proceso, con ENTORNO=produccion de verdad (la app se arma al importarla)
    codigo = (
        "from fastapi.testclient import TestClient\n"
        "from app.main import app\n"
        "c = TestClient(app)\n"
        "print(c.get('/docs').status_code, c.get('/openapi.json').status_code, c.get('/redoc').status_code)\n"
        "print(c.get('/api/salud').headers.get('strict-transport-security'))\n"
    )
    entorno = {
        **os.environ,
        "ENTORNO": "produccion",
        "DATABASE_URL": "sqlite://",
        "JWT_SECRET": SECRETO_BUENO,
        "FRONTEND_URL": "https://brutofood.com.ar",
    }
    r = subprocess.run([sys.executable, "-c", codigo], cwd=BACKEND, env=entorno, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    docs, hsts = r.stdout.strip().splitlines()
    assert docs == "404 404 404"
    assert hsts.startswith("max-age=")


def test_en_produccion_con_secreto_flojo_no_arranca():
    entorno = {**os.environ, "ENTORNO": "produccion", "DATABASE_URL": "sqlite://", "JWT_SECRET": "corto"}
    r = subprocess.run([sys.executable, "-c", "import app.main"], cwd=BACKEND, env=entorno, capture_output=True, text=True, timeout=60)
    assert r.returncode != 0
    assert "JWT_SECRET" in r.stderr


# ---------- render.yaml y .env.example ----------


def test_render_yaml():
    texto = (RAIZ / "render.yaml").read_text(encoding="utf-8")
    assert "--workers 1" in texto  # las salas de WebSocket están en memoria
    assert "healthCheckPath: /api/salud" in texto
    assert "alembic upgrade head &&" in texto
    assert "rootDir: backend" in texto
    claves = set(re.findall(r"- key: (\w+)", texto))
    assert {"ENTORNO", "DATABASE_URL", "JWT_SECRET", "MP_ACCESS_TOKEN", "MP_WEBHOOK_SECRET", "FRONTEND_URL", "BACKEND_URL"} <= claves
    # Ningún secreto con valor escrito: van con sync: false o los genera Render
    for secreto in ("DATABASE_URL", "MP_ACCESS_TOKEN", "MP_WEBHOOK_SECRET"):
        bloque = texto.split(f"- key: {secreto}", 1)[1].split("- key:", 1)[0]
        assert "sync: false" in bloque and "value:" not in bloque


def test_env_example_tiene_todas_las_variables():
    texto = (BACKEND / ".env.example").read_text(encoding="utf-8")
    en_el_ejemplo = set(re.findall(r"^#?\s*([A-Z_]+)=", texto, flags=re.M))
    de_la_app = {nombre.upper() for nombre in Settings.model_fields}
    assert de_la_app - en_el_ejemplo == set()


def test_el_front_queda_en_modo_spa():
    # Cloudflare Pages sirve index.html en cualquier ruta (/panel, /r/...) solo si
    # NO hay un 404.html. Un _redirects con "/* /index.html 200" lo marca como loop
    publico = RAIZ / "frontend" / "public"
    assert not (publico / "404.html").exists()
    assert not (publico / "_redirects").exists()


# ---------- scripts/crear_admin.py ----------


def respuestas(monkeypatch, entradas, claves):
    entradas, claves = iter(entradas), iter(claves)
    monkeypatch.setattr("builtins.input", lambda _="": next(entradas))
    monkeypatch.setattr(crear_admin, "getpass", lambda _="": next(claves))


def test_crea_el_admin(monkeypatch, db, capsys):
    respuestas(monkeypatch, ["Renzo@Bruto.com ", "Renzo"], ["una-clave-larga", "una-clave-larga"])
    assert crear_admin.main() == 0
    u = db.scalar(select(Usuario).where(Usuario.email == "renzo@bruto.com"))
    assert u.rol == Rol.admin and u.activo and u.nombre == "Renzo"
    assert verificar_password("una-clave-larga", u.password_hash)
    # La contraseña no se imprime nunca
    assert "una-clave-larga" not in capsys.readouterr().out


def test_claves_distintas_no_crea(monkeypatch, db):
    respuestas(monkeypatch, ["renzo@bruto.com", "Renzo"], ["una-clave-larga", "otra-clave-larga"])
    assert crear_admin.main() == 1
    assert db.scalar(select(Usuario)) is None


def test_clave_corta_no_crea(monkeypatch, db):
    respuestas(monkeypatch, ["renzo@bruto.com", "Renzo"], ["corta"])
    assert crear_admin.main() == 1
    assert db.scalar(select(Usuario)) is None


def test_si_ya_existe_le_cambia_la_clave(monkeypatch, db, cantina):
    respuestas(monkeypatch, [cantina.email, "s"], ["clave-nueva-123", "clave-nueva-123"])
    assert crear_admin.main() == 0
    db.expire_all()
    u = db.get(Usuario, cantina.id)
    assert u.rol == Rol.admin and verificar_password("clave-nueva-123", u.password_hash)


def test_si_ya_existe_y_dice_que_no_no_toca_nada(monkeypatch, db, cantina):
    antes = cantina.password_hash
    respuestas(monkeypatch, [cantina.email, "n"], [])
    assert crear_admin.main() == 0
    db.expire_all()
    assert db.get(Usuario, cantina.id).password_hash == antes
    assert db.get(Usuario, cantina.id).rol == Rol.cantina
