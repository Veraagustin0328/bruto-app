from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, computed_field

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

    @computed_field
    @property
    def jornada(self) -> date:
        # El día en que arrancó su jornada (de 6 a 6)
        from app.services.caja import fecha_de_jornada

        return fecha_de_jornada(self.created_at)

    @computed_field
    @property
    def de_dias_anteriores(self) -> bool:
        # Quedó colgado de otra jornada: va en la franja roja de arriba
        from app.services.caja import hoy

        return self.jornada < hoy()


class PedidoConAviso(PedidoPanelOut):
    # Para avisarle algo a quien hizo el cambio, ej: que devuelva la plata de MP
    aviso: str | None = None


class AjustesPanel(BaseModel):
    # Lo de Configuración que necesita saber la cantina para armar el panel
    usar_ticketera: bool
    frontend_url: str  # la URL de la tienda (el QR de las canchas apunta acá)


class ReciboWhatsapp(BaseModel):
    # El recibo para mandar por WhatsApp: el texto y el link de wa.me ya armado
    texto: str
    link_recibo: str  # el link corto (/r/:codigo_corto), que muestra lo mismo que /pedido/:codigo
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
    de_dias_anteriores: int = 0  # activos que quedaron de jornadas anteriores


class ClienteOut(BaseModel):
    # Una fila de la pestaña Clientes (solo admin). Todavía no hay puntos
    model_config = ConfigDict(from_attributes=True)

    id: int
    nombre: str
    apellido: str
    telefono: str  # 10 dígitos
    cantidad_pedidos: int
    total_gastado: Precio
    primer_pedido_at: datetime | None
    ultimo_pedido_at: datetime | None
