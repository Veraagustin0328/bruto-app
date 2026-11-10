"""venta mostrador

Revision ID: e3b8d5c2a9f0
Revises: c7e2f9a4d1b6
Create Date: 2026-11-10 20:00:00

Cambios de Renzo, paso 2: modo nuevo "mostrador" y medios de pago nuevos
(qr, tarjeta, transferencia). Los dos se guardan como texto:
- modo es VARCHAR(13) por "comer_adentro": "mostrador" ya entra, no hay que tocarlo.
- metodo_pago es VARCHAR(11) por "mercadopago": "transferencia" tiene 13, hay que agrandarlo.
En Postgres es solo un ALTER COLUMN ... TYPE VARCHAR(13), no reescribe datos.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'e3b8d5c2a9f0'
down_revision: Union[str, Sequence[str], None] = 'c7e2f9a4d1b6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

METODOS_VIEJOS = sa.Enum('mercadopago', 'efectivo', name='metodopago', native_enum=False)
METODOS_NUEVOS = sa.Enum('mercadopago', 'efectivo', 'qr', 'tarjeta', 'transferencia', name='metodopago', native_enum=False)


def upgrade() -> None:
    with op.batch_alter_table('pedidos', schema=None) as batch_op:
        batch_op.alter_column(
            'metodo_pago',
            existing_type=sa.VARCHAR(length=11),
            type_=METODOS_NUEVOS,
            existing_nullable=False,
        )


def downgrade() -> None:
    # Lo nuevo no entra en lo viejo. Para poder volver atrás, las ventas de
    # mostrador pasan a take away y los pagos nuevos a efectivo (ya cobrados).
    # La caja de esos días va a decir "efectivo" aunque hayan sido con tarjeta
    op.execute("UPDATE pedidos SET metodo_pago = 'efectivo' WHERE metodo_pago IN ('qr', 'tarjeta', 'transferencia')")
    op.execute("UPDATE pedidos SET modo = 'take_away' WHERE modo = 'mostrador'")
    with op.batch_alter_table('pedidos', schema=None) as batch_op:
        batch_op.alter_column(
            'metodo_pago',
            existing_type=METODOS_NUEVOS,
            type_=sa.VARCHAR(length=11),
            existing_nullable=False,
        )
