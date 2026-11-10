"""apps de delivery

Revision ID: c7e2f9a4d1b6
Revises: a1c4e9d2b7f3
Create Date: 2026-11-10 18:00:00

Cambios de Renzo, paso 1: en vez de un solo link de PedidosYa, una lista de
apps de delivery (nombre y link). Si ya había un link de PedidosYa cargado,
pasa a ser la primera app de la lista, así no se pierde.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c7e2f9a4d1b6'
down_revision: Union[str, Sequence[str], None] = 'a1c4e9d2b7f3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'apps_delivery',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nombre', sa.String(length=40), nullable=False),
        sa.Column('link', sa.String(length=500), nullable=False),
        sa.Column('orden', sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )

    # El link que ya estaba (si había) pasa a ser "PedidosYa"
    op.execute(
        "INSERT INTO apps_delivery (nombre, link, orden) "
        "SELECT 'PedidosYa', link_pedidosya, 0 FROM configuracion "
        "WHERE id = 1 AND link_pedidosya IS NOT NULL AND link_pedidosya <> ''"
    )

    with op.batch_alter_table('configuracion', schema=None) as batch_op:
        batch_op.drop_column('link_pedidosya')


def downgrade() -> None:
    with op.batch_alter_table('configuracion', schema=None) as batch_op:
        batch_op.add_column(sa.Column('link_pedidosya', sa.String(length=500), nullable=True))

    # Vuelve el link de la primera app (la que esté arriba de todo). Las demás se pierden
    op.execute(
        "UPDATE configuracion SET link_pedidosya = ("
        "SELECT link FROM apps_delivery ORDER BY orden, id LIMIT 1"
        ") WHERE id = 1"
    )
    op.drop_table('apps_delivery')
