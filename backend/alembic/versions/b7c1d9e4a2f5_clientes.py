"""clientes

Revision ID: b7c1d9e4a2f5
Revises: a4d2e8f1c6b3
Create Date: 2026-11-20 19:30:00

Tarea 4, paso 5: tabla `clientes` (por teléfono) con lo que lleva gastado
cada uno. Se arma con los pedidos que ya están pagados y no cancelados, así
el historial no arranca de cero. Los pedidos viejos no se tocan: el teléfono
se normaliza solo para agrupar (los que no se entienden quedan afuera).
"""
import re
from datetime import datetime
from decimal import Decimal
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b7c1d9e4a2f5'
down_revision: Union[str, Sequence[str], None] = 'a4d2e8f1c6b3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def normalizar(texto):
    # Copia de app/telefono.py a propósito: si después cambia, la migración no
    d = re.sub(r"\D", "", texto or "")
    if d.startswith("54") and len(d) >= 12:
        d = d[2:]
        if d.startswith("9"):
            d = d[1:]
    elif d.startswith("9") and len(d) == 11:
        d = d[1:]
    if d.startswith("0"):
        d = d[1:]
    if len(d) == 12:
        for largo in ((2,) if d.startswith("11") else (3, 4)):
            if d[largo:largo + 2] == "15":
                d = d[:largo] + d[largo + 2:]
                break
    return d if len(d) == 10 and d[0] in "123" else None


def upgrade() -> None:
    clientes = op.create_table(
        'clientes',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('telefono', sa.String(length=10), nullable=False),
        sa.Column('nombre', sa.String(length=60), nullable=False),
        sa.Column('apellido', sa.String(length=60), nullable=False),
        sa.Column('total_gastado', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('cantidad_pedidos', sa.Integer(), nullable=False),
        sa.Column('primer_pedido_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('ultimo_pedido_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_clientes_telefono'), 'clientes', ['telefono'], unique=True)

    filas = op.get_bind().execute(sa.text(
        "SELECT telefono, nombre, apellido, total, created_at FROM pedidos "
        "WHERE modo <> 'mostrador' AND estado_pago = 'aprobado' AND estado <> 'cancelado' "
        "ORDER BY created_at, id"
    )).all()
    por_tel = {}
    for tel, nombre, apellido, total, cuando in filas:
        t = normalizar(tel)
        if not t:
            continue
        if isinstance(cuando, str):  # SQLite devuelve la fecha como texto
            cuando = datetime.fromisoformat(cuando)
        c = por_tel.setdefault(t, {
            'telefono': t, 'total_gastado': Decimal(0), 'cantidad_pedidos': 0, 'primer_pedido_at': cuando,
        })
        c['total_gastado'] += Decimal(str(total))
        c['cantidad_pedidos'] += 1
        c['nombre'], c['apellido'], c['ultimo_pedido_at'] = nombre, apellido, cuando
    if por_tel:
        op.bulk_insert(clientes, list(por_tel.values()))


def downgrade() -> None:
    op.drop_index(op.f('ix_clientes_telefono'), table_name='clientes')
    op.drop_table('clientes')
