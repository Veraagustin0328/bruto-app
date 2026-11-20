from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Cliente(Base):
    """Lo que lleva gastado cada cliente de la app, por teléfono. La base para
    un sistema de puntos a futuro (ver DECISIONES.md). Solo cuentan los pedidos
    pagados (MP aprobado o efectivo cobrado) que no se cancelaron.
    Lo arma app/services/clientes.py: nunca se edita a mano."""

    __tablename__ = "clientes"

    id: Mapped[int] = mapped_column(primary_key=True)
    telefono: Mapped[str] = mapped_column(String(10), unique=True, index=True)  # 10 dígitos, ej 2615550142
    nombre: Mapped[str] = mapped_column(String(60))  # el del último pedido pagado
    apellido: Mapped[str] = mapped_column(String(60))
    total_gastado: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    cantidad_pedidos: Mapped[int] = mapped_column(Integer, default=0)
    primer_pedido_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ultimo_pedido_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
