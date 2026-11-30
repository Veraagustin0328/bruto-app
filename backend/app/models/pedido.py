import enum
import secrets
from datetime import datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.usuario import Usuario  # noqa: F401  (para la relación del descuento)


class ModoPedido(str, enum.Enum):
    comer_adentro = "comer_adentro"  # se lo llevan los chicos de BRUTO a la cancha
    take_away = "take_away"          # alguien de afuera pide y retira
    mostrador = "mostrador"          # lo carga la cantina en la caja, ya cobrado
    # el delivery no pasa por nosotros: lo hacen las apps


# Los que puede elegir el cliente desde el celu. Mostrador es solo del panel
MODOS_TIENDA = (ModoPedido.comer_adentro, ModoPedido.take_away)


class MetodoPago(str, enum.Enum):
    mercadopago = "mercadopago"      # Checkout Pro desde el celu (online)
    efectivo = "efectivo"
    # Estos tres son solo del mostrador: el chico de la cantina cobra y lo marca
    qr = "qr"                        # QR de Mercado Pago en la caja
    tarjeta = "tarjeta"              # posnet
    transferencia = "transferencia"


METODOS_TIENDA = (MetodoPago.mercadopago, MetodoPago.efectivo)
METODOS_MOSTRADOR = (MetodoPago.efectivo, MetodoPago.qr, MetodoPago.tarjeta, MetodoPago.transferencia)


class TipoDescuento(str, enum.Enum):
    monto = "monto"            # $2.000
    porcentaje = "porcentaje"  # 10%


class OrigenDescuento(str, enum.Enum):
    mostrador = "mostrador"  # lo puso a mano la cantina al cobrar
    takeaway = "takeaway"    # el % de take away de Configuración (pedidos de la app)


class EstadoPago(str, enum.Enum):
    pendiente = "pendiente"
    aprobado = "aprobado"
    rechazado = "rechazado"


class EstadoPedido(str, enum.Enum):
    pendiente_pago = "pendiente_pago"  # MP sin confirmar, cocina NO lo ve
    recibido = "recibido"
    en_preparacion = "en_preparacion"
    listo = "listo"
    entregado = "entregado"
    cancelado = "cancelado"


def nuevo_codigo() -> str:
    return uuid4().hex


# Para el link corto del recibo (brutofood.com.ar/r/K7f2xQ9a). Sin 0/O/1/l/I,
# que se confunden si alguien lo tiene que leer o dictar
ALFABETO_CORTO = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"
LARGO_CORTO = 8


def nuevo_codigo_corto() -> str:
    # 57^8 = más de 100 billones de combinaciones: no se adivina probando
    return "".join(secrets.choice(ALFABETO_CORTO) for _ in range(LARGO_CORTO))


def _subtotal_por_defecto(contexto):
    # Si nadie lo puso (sin descuento), el subtotal es el total
    return contexto.get_current_parameters()["total"]


class Pedido(Base):
    __tablename__ = "pedidos"

    id: Mapped[int] = mapped_column(primary_key=True)

    # Código largo y random que usa el cliente para ver su pedido.
    # No usamos el id porque cualquiera podría ir probando /pedidos/1, /2, /3...
    # y ver nombre y teléfono de otra gente
    codigo: Mapped[str] = mapped_column(
        String(32), unique=True, index=True, default=nuevo_codigo
    )

    # El mismo pedido pero con un código de 8, para el link del recibo de WhatsApp
    codigo_corto: Mapped[str] = mapped_column(
        String(8), unique=True, index=True, default=nuevo_codigo_corto
    )

    # La "llave" que manda el celu en el header Idempotency-Key (una por intento
    # de checkout). Si con mala señal reintenta, llega la misma y no se duplica
    clave_idempotencia: Mapped[str | None] = mapped_column(String(64), unique=True, index=True)

    # Número corto que ve el cliente y se grita en la cantina (#042).
    # Lo asigna el service, se reinicia en cada jornada
    numero: Mapped[int] = mapped_column(Integer, index=True)

    modo: Mapped[ModoPedido] = mapped_column(Enum(ModoPedido, native_enum=False))

    # Comer acá: el nombre de la ubicación que eligió ("Cancha 3"), copiado de la
    # tabla ubicaciones. Los pedidos de antes de la tarea 4 tienen texto libre
    ubicacion: Mapped[str | None] = mapped_column(String(120))

    # En mostrador el nombre es opcional y no hay apellido ni teléfono: van vacíos ("")
    nombre: Mapped[str] = mapped_column(String(60))
    apellido: Mapped[str] = mapped_column(String(60))
    telefono: Mapped[str] = mapped_column(String(30))
    notas: Mapped[str | None] = mapped_column(Text)

    metodo_pago: Mapped[MetodoPago] = mapped_column(Enum(MetodoPago, native_enum=False))
    estado_pago: Mapped[EstadoPago] = mapped_column(
        Enum(EstadoPago, native_enum=False), default=EstadoPago.pendiente
    )
    estado: Mapped[EstadoPedido] = mapped_column(
        Enum(EstadoPedido, native_enum=False), index=True
    )

    # subtotal = la suma de los items (con extras). total = subtotal - descuento_monto.
    # Los dos los calcula el backend, nunca el celu
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=_subtotal_por_defecto)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2))

    # Descuento (si hubo). Se guarda lo que se usó en ese momento: si después
    # cambia el % de take away, los pedidos viejos quedan como estaban
    descuento_tipo: Mapped[TipoDescuento | None] = mapped_column(Enum(TipoDescuento, native_enum=False))
    descuento_valor: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))  # el 10 de 10% o los $2.000
    descuento_monto: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)  # lo que se descontó en pesos
    descuento_origen: Mapped[OrigenDescuento | None] = mapped_column(Enum(OrigenDescuento, native_enum=False))
    descuento_motivo: Mapped[str | None] = mapped_column(String(120))  # "amigo de Renzo"
    # Quién lo aplicó (solo en el mostrador)
    descuento_usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id", ondelete="SET NULL"))

    mp_preference_id: Mapped[str | None] = mapped_column(String(100))
    mp_payment_id: Mapped[str | None] = mapped_column(String(100))

    # Para el agente de impresión: cuándo salió la comanda. None = no se imprimió
    impreso_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Cuándo se tocó "Mandar recibo" en el panel (la última vez). Es que se abrió
    # WhatsApp con el texto, NO que el mensaje haya llegado. None = nunca
    recibo_enviado_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    items: Mapped[list["PedidoItem"]] = relationship(
        back_populates="pedido", cascade="all, delete-orphan"
    )
    descuento_usuario: Mapped["Usuario | None"] = relationship(lazy="joined")

    @property
    def descuento_por(self) -> str | None:
        # El nombre de quien hizo el descuento, para la caja
        return self.descuento_usuario.nombre if self.descuento_usuario else None


class PedidoItem(Base):
    __tablename__ = "pedido_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    pedido_id: Mapped[int] = mapped_column(ForeignKey("pedidos.id"))
    producto_id: Mapped[int | None] = mapped_column(
        ForeignKey("productos.id", ondelete="SET NULL")
    )

    # Copias al momento de pedir, así si cambian precios o nombres
    # los pedidos viejos quedan como estaban
    nombre_producto: Mapped[str] = mapped_column(String(120))
    precio_unitario: Mapped[Decimal] = mapped_column(Numeric(12, 2))  # base + extras

    cantidad: Mapped[int] = mapped_column(Integer, default=1)
    nota: Mapped[str | None] = mapped_column(String(200))  # "sin pepinillos"

    pedido: Mapped[Pedido] = relationship(back_populates="items")
    opciones: Mapped[list["PedidoItemOpcion"]] = relationship(
        back_populates="item", cascade="all, delete-orphan"
    )


class PedidoItemOpcion(Base):
    __tablename__ = "pedido_item_opciones"

    id: Mapped[int] = mapped_column(primary_key=True)
    pedido_item_id: Mapped[int] = mapped_column(ForeignKey("pedido_items.id"))

    # Todo copiado, mismo motivo que arriba
    nombre_grupo: Mapped[str] = mapped_column(String(80))
    nombre_opcion: Mapped[str] = mapped_column(String(80))
    precio_extra: Mapped[Decimal] = mapped_column(Numeric(12, 2))

    # Ej: 2 x "Extra carne y queso"
    cantidad: Mapped[int] = mapped_column(Integer, default=1)

    item: Mapped[PedidoItem] = relationship(back_populates="opciones")
