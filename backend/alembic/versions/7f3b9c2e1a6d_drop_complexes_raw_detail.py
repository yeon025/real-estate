"""drop complexes.raw_detail (unused 상세정보 조회 제거)

Revision ID: 7f3b9c2e1a6d
Revises: 182aaff04763
Create Date: 2026-12-15 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7f3b9c2e1a6d'
down_revision: Union[str, Sequence[str], None] = '182aaff04763'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_column('complexes', 'raw_detail')


def downgrade() -> None:
    """Downgrade schema."""
    op.add_column('complexes', sa.Column('raw_detail', sa.JSON(), nullable=True))
