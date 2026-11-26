from collections import defaultdict
from datetime import time

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.config import settings

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MAX_TURNOS_POR_DIA = 5


def hhmm(t: time) -> str:
    return t.strftime("%H:%M")


class TurnoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    dia_semana: int  # 0 = lunes ... 6 = domingo
    abre: time
    cierra: time  # si es <= abre, cierra al día siguiente


class TurnoIn(BaseModel):
    dia_semana: int = Field(ge=0, le=6)
    abre: time
    cierra: time

    @field_validator("abre", "cierra")
    @classmethod
    def sin_segundos(cls, v: time):
        return v.replace(second=0, microsecond=0, tzinfo=None)

    @model_validator(mode="after")
    def validar(self):
        dia = DIAS[self.dia_semana]
        corte = time(settings.hora_corte_jornada)
        if self.abre == self.cierra:
            raise ValueError(f"Un turno del {dia} abre y cierra a la misma hora")
        # La jornada arranca a las 6: la madrugada es parte del día anterior
        if self.abre < corte:
            raise ValueError(
                f"Un turno del {dia} arranca a las {hhmm(self.abre)}: antes de las {hhmm(corte)} "
                "es la madrugada del día anterior. Cargalo como un turno del día anterior que pasa la medianoche"
            )
        # Pasa la medianoche: tiene que terminar a las 6 como mucho
        if self.cierra <= self.abre and self.cierra > corte:
            raise ValueError(f"Un turno del {dia} termina después de las {hhmm(corte)} del día siguiente")
        return self

    def minutos(self) -> tuple[int, int]:
        # Desde las 00:00 del día; si pasa la medianoche, el cierre suma 24 hs
        a = self.abre.hour * 60 + self.abre.minute
        c = self.cierra.hour * 60 + self.cierra.minute
        return a, c + (24 * 60 if c <= a else 0)


class TurnosIn(BaseModel):
    # Todos los turnos de la semana de una (reemplaza lo que había). [] = sin horario
    turnos: list[TurnoIn] = Field(max_length=7 * MAX_TURNOS_POR_DIA)

    @field_validator("turnos")
    @classmethod
    def sin_pisarse(cls, v: list[TurnoIn]):
        por_dia = defaultdict(list)
        for t in v:
            por_dia[t.dia_semana].append(t)
        for dia, lista in por_dia.items():
            if len(lista) > MAX_TURNOS_POR_DIA:
                raise ValueError(f"Como mucho {MAX_TURNOS_POR_DIA} turnos por día")
            lista.sort(key=lambda t: t.minutos())
            for antes, despues in zip(lista, lista[1:]):
                if despues.minutos()[0] < antes.minutos()[1]:
                    raise ValueError(
                        f"El {DIAS[dia]} se pisan los turnos de {hhmm(antes.abre)} a {hhmm(antes.cierra)} "
                        f"y de {hhmm(despues.abre)} a {hhmm(despues.cierra)}"
                    )
        return sorted(v, key=lambda t: (t.dia_semana, t.minutos()))


MAX_APPS_DELIVERY = 10


def _limpiar_nombre_app(v: str) -> str:
    v = " ".join(v.split())
    if not v:
        raise ValueError("Ponele un nombre a la app")
    return v


def _validar_https(v: str | None, vacio_ok: bool) -> str | None:
    # "" (o None en el logo) = sin cargar. Si hay algo, tiene que ser https://
    v = (v or "").strip()
    if not v:
        return "" if vacio_ok else None
    if not v.startswith("https://") or len(v) <= len("https://") or " " in v:
        raise ValueError("El link tiene que empezar con https://")
    return v


class AppDeliveryOut(BaseModel):
    # Lo que ve Renzo en Configuración: todas, prendidas y apagadas
    model_config = ConfigDict(from_attributes=True)

    id: int
    nombre: str  # "PedidosYa", "Rappi"...
    url: str  # la tienda de BRUTO en esa app ("" = sin cargar)
    activa: bool
    orden: int
    logo_url: str | None


class AppDeliveryTienda(BaseModel):
    # Lo que ve el cliente: solo las prendidas
    model_config = ConfigDict(from_attributes=True)

    nombre: str
    url: str
    logo_url: str | None


class AppDeliveryNueva(BaseModel):
    nombre: str = Field(min_length=1, max_length=40)
    url: str = Field(default="", max_length=500)
    activa: bool = False
    logo_url: str | None = Field(default=None, max_length=500)

    @field_validator("nombre")
    @classmethod
    def limpiar_nombre(cls, v: str):
        return _limpiar_nombre_app(v)

    @field_validator("url")
    @classmethod
    def validar_url(cls, v: str):
        return _validar_https(v, vacio_ok=True)

    @field_validator("logo_url")
    @classmethod
    def validar_logo(cls, v):
        return _validar_https(v, vacio_ok=False)


class AppDeliveryCambios(BaseModel):
    # Solo lo que viene se cambia. logo_url en null o "" lo borra
    nombre: str | None = Field(default=None, min_length=1, max_length=40)
    url: str | None = Field(default=None, max_length=500)
    activa: bool | None = None
    logo_url: str | None = Field(default=None, max_length=500)

    @field_validator("nombre")
    @classmethod
    def limpiar_nombre(cls, v):
        return None if v is None else _limpiar_nombre_app(v)

    @field_validator("url")
    @classmethod
    def validar_url(cls, v):
        return None if v is None else _validar_https(v, vacio_ok=True)

    @field_validator("logo_url")
    @classmethod
    def validar_logo(cls, v):
        return _validar_https(v, vacio_ok=False)


class OrdenApps(BaseModel):
    ids: list[int] = Field(min_length=1)


MAX_UBICACIONES = 40


def _limpiar_nombre_ubicacion(v: str) -> str:
    v = " ".join(v.split())
    if not v:
        raise ValueError("Ponele un nombre, ej: Cancha 13")
    return v


class UbicacionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nombre: str  # "Cancha 5"
    orden: int
    activa: bool


class UbicacionTienda(BaseModel):
    # Lo que ve el cliente en "Estoy en frente de:"
    model_config = ConfigDict(from_attributes=True)

    id: int
    nombre: str


class UbicacionNueva(BaseModel):
    nombre: str = Field(min_length=1, max_length=40)
    activa: bool = True

    @field_validator("nombre")
    @classmethod
    def limpiar(cls, v: str):
        return _limpiar_nombre_ubicacion(v)


class UbicacionCambios(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=40)
    activa: bool | None = None

    @field_validator("nombre")
    @classmethod
    def limpiar(cls, v):
        return None if v is None else _limpiar_nombre_ubicacion(v)


class OrdenUbicaciones(BaseModel):
    # Todos los ids, en el orden nuevo
    ids: list[int] = Field(min_length=1)


class ConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    pedidos_pausados: bool
    mensaje_cerrado: str
    mensaje_pausado: str
    descuento_takeaway_pct: int
    usar_ticketera: bool
    apps_delivery: list[AppDeliveryOut] = []
    turnos: list[TurnoOut] = []
    ubicaciones: list[UbicacionOut] = []  # todas, prendidas y apagadas


class ConfigCambios(BaseModel):
    pedidos_pausados: bool | None = None
    mensaje_cerrado: str | None = Field(default=None, min_length=3, max_length=300)
    mensaje_pausado: str | None = Field(default=None, min_length=3, max_length=300)
    descuento_takeaway_pct: int | None = Field(default=None, ge=0, le=50)
    usar_ticketera: bool | None = None


class ProximaApertura(BaseModel):
    cuando: str  # "hoy", "mañana" o "el jueves"
    hora: time
    dia_semana: int


class EstadoTienda(BaseModel):
    # Lo que usa el front para mostrar "Cantina abierta" o "Cerrado"
    abierto: bool  # dentro del horario
    pausado: bool  # Renzo pausó los pedidos
    acepta_pedidos: bool  # abierto y no pausado
    mensaje: str | None  # para mostrar si no acepta pedidos
    apps_delivery: list[AppDeliveryTienda]  # las prendidas, en orden. Vacía = no hay delivery
    cierra_a: time | None  # si está abierto, a qué hora cierra el turno de ahora
    turnos_hoy: list[TurnoOut]  # los turnos que arrancan hoy
    proxima_apertura: ProximaApertura | None  # si está cerrado, cuándo abre
    ubicaciones: list[UbicacionTienda]  # solo las activas, en orden
    mercadopago: bool = False  # false = el servidor no tiene credenciales de MP: solo efectivo
    descuento_takeaway_pct: int  # % que se descuenta en los take away (0 = nada)


class PausaIn(BaseModel):
    pausado: bool


class PausaOut(BaseModel):
    # Lo que ve la cantina en el interruptor de "Pausar pedidos"
    model_config = ConfigDict(from_attributes=True)

    pedidos_pausados: bool
    mensaje_pausado: str  # lo que ve el cliente mientras está pausado
