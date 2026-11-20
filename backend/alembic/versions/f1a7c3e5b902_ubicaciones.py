"""ubicaciones

Revision ID: f1a7c3e5b902
Revises: e3b8d5c2a9f0
Create Date: 2026-11-20 18:30:00

Tarea 4, paso 1: las canchas pasan a una tabla que Renzo maneja desde
Configuración (renombrar, ordenar, agregar y apagar). Arranca con
"Cancha 1" a "Cancha 12", todas prendidas.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'f1a7c3e5b902'
down_revision: Union[str, Sequence[str], None] = 'e3b8d5c2a9f0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CANCHAS = 12


def upgrade() -> None:
    ubicaciones = op.create_table(
        'ubicaciones',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nombre', sa.String(length=40), nullable=False),
        sa.Column('orden', sa.Integer(), nullable=False),
        sa.Column('activa', sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.bulk_insert(ubicaciones, [
        {'nombre': f'Cancha {n}', 'orden': n - 1, 'activa': True}
        for n in range(1, CANCHAS + 1)
    ])


def downgrade() -> None:
    op.drop_table('ubicaciones')
