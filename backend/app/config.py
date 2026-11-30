from pathlib import Path

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/.env, se corra desde donde se corra (uvicorn, alembic, scripts)
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"

# Los JWT_SECRET de ejemplo (.env.example y docs). En producción no se aceptan
SECRETOS_DE_EJEMPLO = {
    "cambiame-por-algo-largo-y-random",
    "cambiame",
    "secret",
    "changeme",
}
LARGO_MINIMO_SECRETO = 32


class ConfigInvalida(ValueError):
    """La config no sirve para arrancar (va como error al importar settings)."""


class Settings(BaseSettings):
    # Lee todo del .env, si falta algo obligatorio explota al arrancar (mejor así)
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    # "desarrollo" (tu compu) o "produccion" (Render). En producción: sin /docs,
    # con HSTS y sin arrancar si el JWT_SECRET es flojo
    entorno: str = "desarrollo"

    database_url: str

    jwt_secret: str
    jwt_expira_minutos: int = 720  # 12 hs, un turno largo de la cantina

    mp_access_token: str = ""
    mp_webhook_secret: str = ""

    # Minutos que tiene el cliente para pagar con MP. A esa altura vence el link
    # y la tarea de fondo cancela el pedido si nadie lo pagó
    minutos_para_pagar: int = 30
    # Cada cuánto se fija si hay pedidos de MP vencidos
    segundos_entre_revisiones: int = 60
    # Un pedido de MP que sigue sin pagar a las 2 hs se cancela sí o sí
    # (aunque MP no conteste): es un pago que nunca se completó
    horas_pago_abandonado: int = 2

    # Límites contra abusos (ver app/limites.py)
    limite_pedidos_por_ip: int = 5       # pedidos por IP...
    limite_pedidos_minutos: int = 10     # ...cada tantos minutos
    limite_activos_por_telefono: int = 3  # pedidos en curso a la vez por teléfono
    login_intentos_max: int = 5          # claves mal seguidas con el mismo email...
    login_bloqueo_minutos: int = 15      # ...y queda bloqueado este tiempo
    limite_corto_fallidos: int = 10      # links cortos (/r/...) que no existen, por IP...
    limite_corto_minutos: int = 15       # ...cada tantos minutos (así no se prueban al azar)

    # Fotos de productos. "local" = carpeta backend/uploads servida por FastAPI.
    # En producción hay que pasar a un storage externo (ver app/storage.py)
    storage: str = "local"
    uploads_dir: str = str(Path(__file__).resolve().parent.parent / "uploads")

    frontend_url: str = "http://localhost:5173"
    backend_url: str = "http://localhost:8001"

    zona_horaria: str = "America/Argentina/Mendoza"

    # La numeración de pedidos (#001, #002...) arranca de nuevo a esta hora.
    # No es a las 00:00 porque la cantina cierra pasada la medianoche y
    # no queremos que vuelva al #001 en medio del turno
    hora_corte_jornada: int = 6

    @field_validator("database_url")
    @classmethod
    def con_psycopg(cls, v: str) -> str:
        # Neon (y Render) dan la URL como postgresql://... o postgres://...
        # SQLAlchemy necesita saber que el driver es psycopg 3
        for prefijo in ("postgres://", "postgresql://"):
            if v.startswith(prefijo):
                return "postgresql+psycopg://" + v[len(prefijo):]
        return v

    @field_validator("frontend_url", "backend_url")
    @classmethod
    def sin_barra_final(cls, v: str) -> str:
        # "https://brutofood.com.ar/" rompería el CORS (el navegador manda el origen sin barra)
        return v.strip().rstrip("/")

    @field_validator("entorno")
    @classmethod
    def entorno_conocido(cls, v: str) -> str:
        v = v.strip().lower()
        if v not in ("desarrollo", "produccion"):
            raise ValueError('ENTORNO tiene que ser "desarrollo" o "produccion"')
        return v

    @model_validator(mode="after")
    def produccion_segura(self):
        if self.entorno != "produccion":
            return self
        secreto = self.jwt_secret.strip()
        if secreto.lower() in SECRETOS_DE_EJEMPLO or len(secreto) < LARGO_MINIMO_SECRETO:
            raise ConfigInvalida(
                f"JWT_SECRET no sirve para producción: tiene que tener al menos {LARGO_MINIMO_SECRETO} "
                "caracteres y no ser el del ejemplo. Generá uno con: "
                'python -c "import secrets; print(secrets.token_urlsafe(48))"'
            )
        return self

    @property
    def es_produccion(self) -> bool:
        return self.entorno == "produccion"


settings = Settings()
