from datetime import time

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


class HorarioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    dia_semana: int  # 0 = lunes ... 6 = domingo
    abierto: bool
    abre: time
    cierra: time


class HorarioIn(BaseModel):
    dia_semana: int = Field(ge=0, le=6)
    abierto: bool = True
    abre: time
    cierra: time  # si es antes que "abre", cierra al día siguiente (pasada la medianoche)

    @model_validator(mode="after")
    def validar(self):
        if self.abre == self.cierra:
            raise ValueError(f"El {DIAS[self.dia_semana]} abre y cierra a la misma hora")
        return self


class HorariosIn(BaseModel):
    # Los 7 días de una, así no queda ninguno a medias
    dias: list[HorarioIn] = Field(min_length=7, max_length=7)

    @field_validator("dias")
    @classmethod
    def todos_los_dias(cls, v):
        if sorted(d.dia_semana for d in v) != list(range(7)):
            raise ValueError("Tienen que venir los 7 días, del 0 (lunes) al 6 (domingo), una vez cada uno")
        return v


MAX_APPS_DELIVERY = 10


class AppDeliveryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    nombre: str  # "PedidosYa", "Rappi"...
    link: str  # la tienda de BRUTO en esa app


class AppDeliveryIn(BaseModel):
    nombre: str = Field(min_length=1, max_length=40)
    link: str = Field(max_length=500)

    @field_validator("nombre")
    @classmethod
    def limpiar_nombre(cls, v: str):
        v = " ".join(v.split())
        if not v:
            raise ValueError("Ponele un nombre a la app")
        return v

    @field_validator("link")
    @classmethod
    def validar_link(cls, v: str):
        v = v.strip()
        if not v.startswith("https://") or len(v) <= len("https://"):
            raise ValueError("El link tiene que empezar con https://")
        return v


class AppsDeliveryIn(BaseModel):
    # La lista entera, en el orden en que se muestran. Lista vacía = sin delivery
    apps: list[AppDeliveryIn] = Field(max_length=MAX_APPS_DELIVERY)

    @field_validator("apps")
    @classmethod
    def sin_repetir(cls, v):
        nombres = [a.nombre.lower() for a in v]
        if len(nombres) != len(set(nombres)):
            raise ValueError("Hay dos apps con el mismo nombre")
        return v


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
    apps_delivery: list[AppDeliveryOut] = []
    horarios: list[HorarioOut] = []
    ubicaciones: list[UbicacionOut] = []  # todas, prendidas y apagadas


class ConfigCambios(BaseModel):
    pedidos_pausados: bool | None = None
    mensaje_cerrado: str | None = Field(default=None, min_length=3, max_length=300)
    mensaje_pausado: str | None = Field(default=None, min_length=3, max_length=300)


class EstadoTienda(BaseModel):
    # Lo que usa el front para mostrar "Cantina abierta" o "Cerrado"
    abierto: bool  # dentro del horario
    pausado: bool  # Renzo pausó los pedidos
    acepta_pedidos: bool  # abierto y no pausado
    mensaje: str | None  # para mostrar si no acepta pedidos
    apps_delivery: list[AppDeliveryOut]  # PedidosYa y las que cargue Renzo. Vacía = no hay delivery
    horario_hoy: HorarioOut | None
    ubicaciones: list[UbicacionTienda]  # solo las activas, en orden


class PausaIn(BaseModel):
    pausado: bool


class PausaOut(BaseModel):
    # Lo que ve la cantina en el interruptor de "Pausar pedidos"
    model_config = ConfigDict(from_attributes=True)

    pedidos_pausados: bool
    mensaje_pausado: str  # lo que ve el cliente mientras está pausado
