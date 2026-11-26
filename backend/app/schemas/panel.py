from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models import EstadoPago, EstadoPedido, MetodoPago, ModoPedido, OrigenDescuento, TipoDescuento
from app.schemas.pedido import ItemOut
from app.schemas.tipos import Precio


class PedidoPanelOut(BaseModel):
    # Lo mismo que ve el cliente, más lo que necesita la cantina:
    # id, teléfono y si ya salió la comanda
    model_config = ConfigDict(from_attributes=True)

    id: int
    numero: int
    modo: ModoPedido
    ubicacion: str | None
    nombre: str
    apellido: str
    telefono: str
    metodo_pago: MetodoPago
    estado_pago: EstadoPago
    estado: EstadoPedido
    subtotal: Precio
    descuento_tipo: TipoDescuento | None
    descuento_valor: Precio | None
    descuento_monto: Precio
    descuento_origen: OrigenDescuento | None
    descuento_motivo: str | None
    descuento_por: str | None  # el usuario que hizo el descuento en el mostrador
    total: Precio
    notas: str | None
    items: list[ItemOut]
    impreso_at: datetime | None
    recibo_enviado_at: datetime | None  # cuándo se tocó "Mandar recibo" (no si llegó)
    created_at: datetime
    updated_at: datetime


class PedidoConAviso(PedidoPanelOut):
    # Para avisarle algo a quien hizo el cambio, ej: que devuelva la plata de MP
    aviso: str | None = None


class AjustesPanel(BaseModel):
    # Lo de Configuración que necesita saber la cantina para armar el panel
    usar_ticketera: bool


class ReciboWhatsapp(BaseModel):
    # El recibo para mandar por WhatsApp: el texto y el link de wa.me ya armado
    texto: str
    link_recibo: str  # la pantalla del pedido (/pedido/:codigo)
    telefono: str     # 549 + los 10 dígitos
    link_whatsapp: str


class CambioEstado(BaseModel):
    estado: EstadoPedido


class ResumenDia(BaseModel):
    # Los cuadritos de arriba del panel
    pedidos: int
    vendido: Precio
    efectivo_a_cobrar: Precio
    esperando_pago_mp: int
