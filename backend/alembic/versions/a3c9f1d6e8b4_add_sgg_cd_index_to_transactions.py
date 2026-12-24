"""add sgg_cd index to sale/rent transactions

Revision ID: a3c9f1d6e8b4
Revises: f2a7c4e9d1b3
Create Date: 2026-12-24 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'a3c9f1d6e8b4'
down_revision: Union[str, Sequence[str], None] = 'f2a7c4e9d1b3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_index('ix_sale_transactions_sgg_cd', 'sale_transactions', ['sgg_cd'])
    op.create_index('ix_rent_transactions_sgg_cd', 'rent_transactions', ['sgg_cd'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_rent_transactions_sgg_cd', table_name='rent_transactions')
    op.drop_index('ix_sale_transactions_sgg_cd', table_name='sale_transactions')
