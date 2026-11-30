from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, computed_field

from typing import Literal

from app.models import MetodoPago, ModoPedido, OrigenDescuento, TipoDescuento
from app.schemas.tipos import Precio


class NumerosCaja(BaseModel):
    pedidos: int  # los que llegaron a la cocina (sin cancelados ni MP sin pagar)
    vendido: Precio  # lo cobrado, con todos los medios de pago
    mercadopago: Precio  # Mercado Pago online (desde el celu)
    efectivo_cobrado: Precio
    qr: Precio  # QR de Mercado Pago en el mostrador
    tarjeta: Precio
    transferencia: Precio
    pedidos_app: int  # desde el celu (comer adentro y take away)
    pedidos_mostrador: int
    vendido_app: Precio
    vendido_mostrador: Precio
    efectivo_a_cobrar: Precio
    descuentos: Precio  # lo que se descontó en pesos (mostrador + take away)
    pedidos_con_descuento: int
    cancelados: int  # cancelados que habían entrado a la cocina
    mp_sin_pagar: int  # pedidos de MP que nadie pagó y se cancelaron solos


class PorModo(BaseModel):
    modo: ModoPedido
    pedidos: int
    total: Precio


class PorCanal(BaseModel):
    canal: Literal["app", "mostrador"]
    pedidos: int
    total: Precio  # de los pedidos válidos, cobrados o no
    vendido: Precio  # lo ya cobrado


class PorMetodo(BaseModel):
    metodo: MetodoPago
    pedidos: int
    total: Precio  # lo cobrado con ese medio


class ProductoVendido(BaseModel):
    nombre: str
    cantidad: int
    total: Precio


class VentaPorHora(BaseModel):
    hora: int  # 0 a 23, hora de Mendoza
    pedidos: int
    total: Precio


class PedidoConDescuento(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    numero: int
    modo: ModoPedido
    created_at: datetime
    subtotal: Precio
    total: Precio
    descuento_tipo: TipoDescuento | None
    descuento_valor: Precio | None
    descuento_monto: Precio
    descuento_origen: OrigenDescuento | None
    descuento_motivo: str | None
    descuento_por: str | None  # quién lo hizo (mostrador). En take away es automático


class PedidoColgado(BaseModel):
    # Un pedido activo que quedó de otra jornada (para el aviso rojo de la caja)
    model_config = ConfigDict(from_attributes=True)

    id: int
    numero: int
    estado: str
    metodo_pago: MetodoPago
    total: Precio
    created_at: datetime

    @computed_field
    @property
    def jornada(self) -> date:
        from app.services.caja import fecha_de_jornada

        return fecha_de_jornada(self.created_at)


class CajaDia(NumerosCaja):
    fecha: date  # el día en que arrancó la jornada
    desde: datetime  # 6 AM de ese día
    hasta: datetime  # 6 AM del día siguiente
    ticket_promedio: Precio
    por_modo: list[PorModo]
    por_canal: list[PorCanal]  # app y mostrador
    por_metodo: list[PorMetodo]  # efectivo, MP online, QR, tarjeta, transferencia
    productos: list[ProductoVendido]  # los 10 más vendidos
    por_hora: list[VentaPorHora]  # las 24 horas, en el orden de la jornada (6, 7... 5)
    con_descuento: list[PedidoConDescuento]  # los pedidos con descuento, en orden
    # Los activos de jornadas anteriores que nadie cerró (hoy, no de la fecha elegida)
    colgados: list[PedidoColgado] = []


class DiaHistorial(NumerosCaja):
    fecha: date


class CajaHistorial(BaseModel):
    desde: date
    hasta: date
    dias: list[DiaHistorial]
    totales: NumerosCaja
