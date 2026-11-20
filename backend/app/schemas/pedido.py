import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models import (
    METODOS_MOSTRADOR,
    METODOS_TIENDA,
    MODOS_TIENDA,
    EstadoPago,
    EstadoPedido,
    MetodoPago,
    ModoPedido,
)
from app.schemas.tipos import Precio

# ---------- lo que manda el celu ----------


class OpcionElegida(BaseModel):
    opcion_id: int
    cantidad: int = Field(default=1, ge=1, le=10)


class ItemNuevo(BaseModel):
    producto_id: int
    cantidad: int = Field(default=1, ge=1, le=20)
    opciones: list[OpcionElegida] = Field(default_factory=list, max_length=20)
    nota: str | None = Field(default=None, max_length=200)

    @field_validator("nota")
    @classmethod
    def limpiar_nota(cls, v):
        v = (v or "").strip()
        return v or None


class PedidoNuevo(BaseModel):
    modo: ModoPedido
    # Comer acá: una de las ubicaciones de Configuración ("Estoy en frente de: Cancha 5").
    # No hay texto libre. El nombre lo pone el backend
    ubicacion_id: int | None = None

    nombre: str = Field(min_length=2, max_length=60)
    apellido: str = Field(min_length=2, max_length=60)
    telefono: str

    metodo_pago: MetodoPago
    notas: str | None = Field(default=None, max_length=300)

    items: list[ItemNuevo] = Field(min_length=1, max_length=30)

    @field_validator("nombre", "apellido")
    @classmethod
    def limpiar_texto(cls, v: str):
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("tiene que tener al menos 2 letras")
        return v

    @field_validator("telefono")
    @classmethod
    def validar_telefono(cls, v: str):
        # Aceptamos "261 555-0142", "+54 9 261 5550142", etc. Guardamos solo números
        solo_numeros = re.sub(r"\D", "", v)
        if not 8 <= len(solo_numeros) <= 15:
            raise ValueError("el teléfono no parece válido")
        return solo_numeros

    @field_validator("modo")
    @classmethod
    def modo_de_la_tienda(cls, v: ModoPedido):
        # El mostrador lo carga la cantina desde el panel, no el celu
        if v not in MODOS_TIENDA:
            raise ValueError("Elegí comer adentro o take away")
        return v

    @field_validator("metodo_pago")
    @classmethod
    def pago_de_la_tienda(cls, v: MetodoPago):
        if v not in METODOS_TIENDA:
            raise ValueError("Desde el celu se paga con Mercado Pago o en efectivo")
        return v

    @model_validator(mode="after")
    def validar_ubicacion(self):
        if self.modo == ModoPedido.comer_adentro:
            if self.ubicacion_id is None:
                raise ValueError("Elegí frente a qué cancha estás así te lo llevamos")
        else:
            # En take away no tiene sentido guardar una ubicación
            self.ubicacion_id = None
        return self


class PedidoMostrador(BaseModel):
    """Lo que carga el chico de la cantina en la caja. Entra ya cobrado."""

    items: list[ItemNuevo] = Field(min_length=1, max_length=50)
    # Para cantarlo cuando sale ("¡Lucas, tu burger!"). Opcional
    nombre: str | None = Field(default=None, max_length=60)
    metodo_pago: MetodoPago

    @field_validator("nombre")
    @classmethod
    def limpiar_nombre(cls, v):
        return " ".join((v or "").split()) or None

    @field_validator("metodo_pago")
    @classmethod
    def pago_del_mostrador(cls, v: MetodoPago):
        if v not in METODOS_MOSTRADOR:
            raise ValueError("En el mostrador se cobra en efectivo, QR, tarjeta o transferencia")
        return v


# ---------- lo que devolvemos ----------


class ItemOpcionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    nombre_grupo: str
    nombre_opcion: str
    precio_extra: Precio
    cantidad: int


class ItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    nombre_producto: str
    precio_unitario: Precio
    cantidad: int
    nota: str | None
    opciones: list[ItemOpcionOut]


class PedidoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    codigo: str
    numero: int
    modo: ModoPedido
    ubicacion: str | None
    nombre: str
    apellido: str
    metodo_pago: MetodoPago
    estado_pago: EstadoPago
    estado: EstadoPedido
    total: Precio
    notas: str | None
    items: list[ItemOut]
    created_at: datetime
