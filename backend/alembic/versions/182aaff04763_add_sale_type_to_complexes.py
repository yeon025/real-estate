"""add sale_type to complexes

Revision ID: 182aaff04763
Revises: 41139359251a
Create Date: 2026-12-15 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '182aaff04763'
down_revision: Union[str, Sequence[str], None] = '41139359251a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('complexes', sa.Column('sale_type', sa.String(length=20), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('complexes', 'sale_type')
