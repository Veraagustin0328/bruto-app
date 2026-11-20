"""apps de delivery con prender/apagar

Revision ID: a4d2e8f1c6b3
Revises: f1a7c3e5b902
Create Date: 2026-11-20 19:00:00

Tarea 4, paso 3:
- `link` pasa a llamarse `url` y puede quedar vacía (hasta que Renzo la cargue).
- `activa`: las que ya estaban cargadas quedan prendidas (antes se mostraban todas).
- `logo_url` opcional.
- Seed: PedidosYa y Rappi apagadas y sin url, si no estaban ya.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a4d2e8f1c6b3'
down_revision: Union[str, Sequence[str], None] = 'f1a7c3e5b902'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SEED = ['PedidosYa', 'Rappi']


def upgrade() -> None:
    with op.batch_alter_table('apps_delivery', schema=None) as batch_op:
        batch_op.alter_column('link', new_column_name='url', existing_type=sa.String(length=500), existing_nullable=False)
        batch_op.add_column(sa.Column('activa', sa.Boolean(), nullable=False, server_default=sa.true()))
        batch_op.add_column(sa.Column('logo_url', sa.String(length=500), nullable=True))
    # El server_default era solo para prender las que ya había: las nuevas arrancan apagadas (lo pone el modelo)
    with op.batch_alter_table('apps_delivery', schema=None) as batch_op:
        batch_op.alter_column('activa', server_default=None, existing_type=sa.Boolean(), existing_nullable=False)

    con = op.get_bind()
    tabla = sa.table(
        'apps_delivery',
        sa.column('nombre', sa.String), sa.column('url', sa.String),
        sa.column('activa', sa.Boolean), sa.column('orden', sa.Integer),
    )
    existentes = {n.lower() for (n,) in con.execute(sa.text("SELECT nombre FROM apps_delivery"))}
    orden = con.execute(sa.text("SELECT COALESCE(MAX(orden), -1) FROM apps_delivery")).scalar()
    nuevas = []
    for nombre in SEED:
        if nombre.lower() in existentes:
            continue
        orden += 1
        nuevas.append({'nombre': nombre, 'url': '', 'activa': False, 'orden': orden})
    if nuevas:
        op.bulk_insert(tabla, nuevas)


def downgrade() -> None:
    # Antes no había apps sin link ni apagadas: las sin link se borran y las
    # apagadas con link vuelven a mostrarse (lo de antes era "todas se ven")
    op.execute("DELETE FROM apps_delivery WHERE url = ''")
    with op.batch_alter_table('apps_delivery', schema=None) as batch_op:
        batch_op.drop_column('logo_url')
        batch_op.drop_column('activa')
        batch_op.alter_column('url', new_column_name='link', existing_type=sa.String(length=500), existing_nullable=False)
