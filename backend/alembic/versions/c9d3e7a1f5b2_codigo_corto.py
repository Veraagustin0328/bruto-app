"""codigo corto

Revision ID: c9d3e7a1f5b2
Revises: b2e7d4a9c6f1
Create Date: 2026-11-29 23:30:00

Tarea 7, paso 2: el código de 8 para el link corto del recibo (/r/K7f2xQ9a).
Los pedidos que ya existen también reciben el suyo, así sus links andan.
"""
import secrets
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c9d3e7a1f5b2'
down_revision: Union[str, Sequence[str], None] = 'b2e7d4a9c6f1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Copia de app/models/pedido.py: una migración no importa la app (si mañana
# cambia el modelo, esta tiene que seguir haciendo lo mismo)
ALFABETO = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"


def _codigo() -> str:
    return "".join(secrets.choice(ALFABETO) for _ in range(8))


def upgrade() -> None:
    # 1) la columna vacía, 2) un código para cada pedido, 3) obligatoria y única
    with op.batch_alter_table('pedidos', schema=None) as batch_op:
        batch_op.add_column(sa.Column('codigo_corto', sa.String(length=8), nullable=True))

    conexion = op.get_bind()
    pedidos = sa.table('pedidos', sa.column('id', sa.Integer), sa.column('codigo_corto', sa.String))
    usados: set[str] = set()
    for (pid,) in conexion.execute(sa.select(pedidos.c.id)).all():
        codigo = _codigo()
        while codigo in usados:
            codigo = _codigo()
        usados.add(codigo)
        conexion.execute(pedidos.update().where(pedidos.c.id == pid).values(codigo_corto=codigo))

    with op.batch_alter_table('pedidos', schema=None) as batch_op:
        batch_op.alter_column('codigo_corto', existing_type=sa.String(length=8), nullable=False)
        batch_op.create_index(batch_op.f('ix_pedidos_codigo_corto'), ['codigo_corto'], unique=True)


def downgrade() -> None:
    with op.batch_alter_table('pedidos', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_pedidos_codigo_corto'))
        batch_op.drop_column('codigo_corto')
