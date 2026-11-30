import asyncio
import mimetypes
from contextlib import asynccontextmanager

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app import database, storage, ws
from app.config import settings
from app.routers import auth, carta, config, impresion, pagos, panel, tienda
from app.services.vencidos import revisar_cada_tanto


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Al arrancar: la tarea que cancela los pedidos de MP que nadie pagó
    tarea = asyncio.create_task(revisar_cada_tanto())
    app.state.tarea_vencidos = tarea
    yield
    # Al apagar: la corto prolijo
    tarea.cancel()
    try:
        await tarea
    except asyncio.CancelledError:
        pass


# En producción no se publica la documentación (/docs, /redoc, /openapi.json):
# no hace falta que cualquiera vea todas las rutas del panel
docs = {} if not settings.es_produccion else {"docs_url": None, "redoc_url": None, "openapi_url": None}
app = FastAPI(title="BRUTO API", version="0.1.0", lifespan=lifespan, **docs)

# El front (React) corre en otro dominio, sin esto el navegador le bloquea las
# llamadas a la API. Solo FRONTEND_URL. Sin cookies: el panel usa el token en
# el header Authorization, así que no hace falta allow_credentials
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    # Para que el front lea el nombre del archivo del CSV de clientes
    expose_headers=["Content-Disposition"],
)


@app.middleware("http")
async def headers_seguros(request: Request, call_next):
    respuesta = await call_next(request)
    h = respuesta.headers
    h.setdefault("X-Content-Type-Options", "nosniff")  # que el navegador no adivine tipos
    h.setdefault("X-Frame-Options", "DENY")  # que nadie meta la API en un iframe
    h.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if settings.es_produccion:
        # Siempre por https (Render ya tiene el certificado)
        h.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return respuesta


app.include_router(tienda.router)
app.include_router(auth.router)
app.include_router(panel.router)
app.include_router(pagos.router)
app.include_router(carta.router)
app.include_router(impresion.router)
app.include_router(config.router)
app.include_router(ws.router)

# Las fotos de los productos, mientras se guarden en el disco (desarrollo)
if settings.storage == "local":
    # En Windows Python no siempre conoce .webp y lo mandaría como archivo para bajar
    mimetypes.add_type("image/webp", ".webp")
    Path(settings.uploads_dir).mkdir(parents=True, exist_ok=True)
    app.mount(storage.PREFIJO_URL, StaticFiles(directory=settings.uploads_dir), name="uploads")


@app.get("/api/salud", tags=["Sistema"])
def salud():
    # El health check de Render: que el backend esté vivo y llegue a la base.
    # Sin sesión del ORM, un SELECT 1 y listo (tiene que contestar rápido)
    try:
        with database.engine.connect() as conexion:
            conexion.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(status_code=503, content={"ok": False, "base": "sin conexión"})
    return {"ok": True, "base": "ok"}
