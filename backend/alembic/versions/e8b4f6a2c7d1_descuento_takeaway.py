"""descuento take away

Revision ID: e8b4f6a2c7d1
Revises: d5a9c2f7b1e8
Create Date: 2026-11-20 21:00:00

Tarea 4, paso 9: % de descuento para los take away de la app. Arranca en 0.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'e8b4f6a2c7d1'
down_revision: Union[str, Sequence[str], None] = 'd5a9c2f7b1e8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('configuracion', schema=None) as batch_op:
        batch_op.add_column(sa.Column('descuento_takeaway_pct', sa.Integer(), nullable=False, server_default='0'))
    with op.batch_alter_table('configuracion', schema=None) as batch_op:
        batch_op.alter_column('descuento_takeaway_pct', existing_type=sa.Integer(), server_default=None)


def downgrade() -> None:
    with op.batch_alter_table('configuracion', schema=None) as batch_op:
        batch_op.drop_column('descuento_takeaway_pct')
