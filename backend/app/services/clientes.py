"""Historial de cada cliente (la base para los puntos, que todavía no existen).

Cada vez que un pedido queda pagado o se cancela, se recalcula el cliente de ese
teléfono desde sus pedidos. Recalcular (en vez de sumar y restar) hace que dé
siempre bien aunque se llame dos veces o un pedido pagado se cancele después.
"""
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Cliente, EstadoPago, EstadoPedido, ModoPedido, Pedido


def cuenta(p: Pedido) -> bool:
    # Pagado y no cancelado. El mostrador no tiene teléfono
    return p.modo != ModoPedido.mostrador and p.estado_pago == EstadoPago.aprobado and p.estado != EstadoPedido.cancelado


def actualizar(db: Session, telefono: str):
    """Recalcula el cliente de este teléfono. No commitea: va en la misma
    transacción que el cambio del pedido."""
    if not telefono:
        return
    db.flush()  # la sesión no hace autoflush: que la consulta vea el cambio de recién
    pagados = [
        p for p in db.scalars(select(Pedido).where(Pedido.telefono == telefono).order_by(Pedido.created_at, Pedido.id))
        if cuenta(p)
    ]
    cliente = db.scalar(select(Cliente).where(Cliente.telefono == telefono))
    if cliente is None and not pagados:
        return

    if cliente is None:
        cliente = Cliente(telefono=telefono, nombre=pagados[-1].nombre, apellido=pagados[-1].apellido)
        try:
            # Si justo otro pedido del mismo teléfono lo creó, uso ese
            with db.begin_nested():
                db.add(cliente)
                db.flush()
        except IntegrityError:
            cliente = db.scalar(select(Cliente).where(Cliente.telefono == telefono))

    ultimo = pagados[-1] if pagados else None
    if ultimo is not None:
        cliente.nombre, cliente.apellido = ultimo.nombre, ultimo.apellido
    cliente.total_gastado = sum((Decimal(p.total) for p in pagados), Decimal(0))
    cliente.cantidad_pedidos = len(pagados)
    cliente.primer_pedido_at = pagados[0].created_at if pagados else None
    cliente.ultimo_pedido_at = ultimo.created_at if ultimo else None
