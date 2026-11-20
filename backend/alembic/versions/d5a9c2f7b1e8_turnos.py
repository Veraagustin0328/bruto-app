"""turnos

Revision ID: d5a9c2f7b1e8
Revises: c3f8a1d6e9b4
Create Date: 2026-11-20 20:30:00

Tarea 4, paso 8: el horario fijo (un horario por día) pasa a turnos: un día
puede tener 0, 1 o más. Lo que había se pasa tal cual: cada día que abría es
un turno (por defecto 18:00 a 00:30 todos los días). Si la tabla estaba
vacía, se cargan esos 18:00 a 00:30.
"""
from datetime import time
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd5a9c2f7b1e8'
down_revision: Union[str, Sequence[str], None] = 'c3f8a1d6e9b4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _hora(v):
    # SQLite devuelve la hora como texto
    return time.fromisoformat(v) if isinstance(v, str) else v


def upgrade() -> None:
    turnos = op.create_table(
        'turnos',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('dia_semana', sa.Integer(), nullable=False),
        sa.Column('abre', sa.Time(), nullable=False),
        sa.Column('cierra', sa.Time(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    con = op.get_bind()
    viejos = con.execute(sa.text("SELECT dia_semana, abierto, abre, cierra FROM horarios ORDER BY dia_semana")).all()
    if viejos:
        filas = [
            {'dia_semana': dia, 'abre': _hora(abre), 'cierra': _hora(cierra)}
            for dia, abierto, abre, cierra in viejos if abierto
        ]
    else:
        filas = [{'dia_semana': dia, 'abre': time(18, 0), 'cierra': time(0, 30)} for dia in range(7)]
    if filas:
        op.bulk_insert(turnos, filas)
    op.drop_table('horarios')


def downgrade() -> None:
    # Un horario por día: me quedo con el primer turno de cada uno. Los días
    # sin turnos quedan como "no abre". Si había dos turnos, el segundo se pierde
    horarios = op.create_table(
        'horarios',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('dia_semana', sa.Integer(), nullable=False),
        sa.Column('abierto', sa.Boolean(), nullable=False),
        sa.Column('abre', sa.Time(), nullable=False),
        sa.Column('cierra', sa.Time(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('dia_semana'),
    )
    con = op.get_bind()
    primeros = {}
    for dia, abre, cierra in con.execute(sa.text("SELECT dia_semana, abre, cierra FROM turnos ORDER BY dia_semana, abre")):
        primeros.setdefault(dia, (_hora(abre), _hora(cierra)))
    op.bulk_insert(horarios, [
        {'dia_semana': d, 'abierto': d in primeros,
         'abre': primeros.get(d, (time(18), time(0, 30)))[0], 'cierra': primeros.get(d, (time(18), time(0, 30)))[1]}
        for d in range(7)
    ])
    op.drop_table('turnos')
