"""add preferred dong/ho to user_favorite_complexes

Revision ID: c3f7a1d4e9b2
Revises: b9106aa56cdb
Create Date: 2026-12-14 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3f7a1d4e9b2'
down_revision: Union[str, Sequence[str], None] = 'b9106aa56cdb'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('user_favorite_complexes', sa.Column('preferred_dong', sa.String(length=20), nullable=True))
    op.add_column('user_favorite_complexes', sa.Column('preferred_ho', sa.String(length=20), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('user_favorite_complexes', 'preferred_ho')
    op.drop_column('user_favorite_complexes', 'preferred_dong')
