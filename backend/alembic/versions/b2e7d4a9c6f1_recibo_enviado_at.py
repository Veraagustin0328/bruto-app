"""recibo enviado at

Revision ID: b2e7d4a9c6f1
Revises: f4c2a8e6b1d3
Create Date: 2026-11-26 09:00:00

Tarea 6, paso 2: cuándo se tocó "Mandar recibo" en el panel. Ojo: es que se
tocó el botón, no que el mensaje haya llegado (eso lo vamos a saber con la API).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b2e7d4a9c6f1'
down_revision: Union[str, Sequence[str], None] = 'f4c2a8e6b1d3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('pedidos', schema=None) as batch_op:
        batch_op.add_column(sa.Column('recibo_enviado_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('pedidos', schema=None) as batch_op:
        batch_op.drop_column('recibo_enviado_at')
