"""descuentos en el pedido

Revision ID: c3f8a1d6e9b4
Revises: b7c1d9e4a2f5
Create Date: 2026-11-20 20:00:00

Tarea 4, paso 7 (y lo usa el 9): subtotal y descuento en cada pedido.
Los pedidos que ya estaban no tuvieron descuento: subtotal = total y
descuento_monto = 0.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c3f8a1d6e9b4'
down_revision: Union[str, Sequence[str], None] = 'b7c1d9e4a2f5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TIPOS = sa.Enum('monto', 'porcentaje', name='tipodescuento', native_enum=False)
ORIGENES = sa.Enum('mostrador', 'takeaway', name='origendescuento', native_enum=False)
FK = 'fk_pedidos_descuento_usuario_id_usuarios'


def upgrade() -> None:
    with op.batch_alter_table('pedidos', schema=None) as batch_op:
        batch_op.add_column(sa.Column('subtotal', sa.Numeric(precision=12, scale=2), nullable=True))
        batch_op.add_column(sa.Column('descuento_tipo', TIPOS, nullable=True))
        batch_op.add_column(sa.Column('descuento_valor', sa.Numeric(precision=12, scale=2), nullable=True))
        batch_op.add_column(sa.Column('descuento_monto', sa.Numeric(precision=12, scale=2), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('descuento_origen', ORIGENES, nullable=True))
        batch_op.add_column(sa.Column('descuento_motivo', sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column('descuento_usuario_id', sa.Integer(), nullable=True))
        batch_op.create_foreign_key(FK, 'usuarios', ['descuento_usuario_id'], ['id'], ondelete='SET NULL')

    # Lo que ya estaba: sin descuento
    op.execute("UPDATE pedidos SET subtotal = total")

    with op.batch_alter_table('pedidos', schema=None) as batch_op:
        batch_op.alter_column('subtotal', existing_type=sa.Numeric(precision=12, scale=2), nullable=False)
        # El 0 de arriba era para las filas viejas; los nuevos lo pone el backend
        batch_op.alter_column('descuento_monto', existing_type=sa.Numeric(precision=12, scale=2), server_default=None)


def downgrade() -> None:
    # Ojo: el total ya tiene el descuento restado y queda así (es lo que se cobró)
    with op.batch_alter_table('pedidos', schema=None) as batch_op:
        batch_op.drop_constraint(FK, type_='foreignkey')
        batch_op.drop_column('descuento_usuario_id')
        batch_op.drop_column('descuento_motivo')
        batch_op.drop_column('descuento_origen')
        batch_op.drop_column('descuento_monto')
        batch_op.drop_column('descuento_valor')
        batch_op.drop_column('descuento_tipo')
        batch_op.drop_column('subtotal')
