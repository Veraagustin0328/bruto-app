"""usar ticketera

Revision ID: f4c2a8e6b1d3
Revises: e8b4f6a2c7d1
Create Date: 2026-11-25 23:30:00

Tarea 5, paso 1: el interruptor "Usar ticketera". Arranca apagado: por ahora
la cocina trabaja con la pantalla /cocina.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'f4c2a8e6b1d3'
down_revision: Union[str, Sequence[str], None] = 'e8b4f6a2c7d1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('configuracion', schema=None) as batch_op:
        batch_op.add_column(sa.Column('usar_ticketera', sa.Boolean(), nullable=False, server_default=sa.false()))
    with op.batch_alter_table('configuracion', schema=None) as batch_op:
        batch_op.alter_column('usar_ticketera', existing_type=sa.Boolean(), server_default=None)


def downgrade() -> None:
    with op.batch_alter_table('configuracion', schema=None) as batch_op:
        batch_op.drop_column('usar_ticketera')
