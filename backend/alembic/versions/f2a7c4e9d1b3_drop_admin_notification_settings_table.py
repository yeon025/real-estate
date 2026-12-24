"""drop admin_notification_settings table

Revision ID: f2a7c4e9d1b3
Revises: e5a1c9d3b7f2
Create Date: 2026-12-24 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'f2a7c4e9d1b3'
down_revision: Union[str, Sequence[str], None] = 'e5a1c9d3b7f2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_table('admin_notification_settings')


def downgrade() -> None:
    """Downgrade schema."""
    op.create_table('admin_notification_settings',
    sa.Column('admin_user_id', sa.BigInteger(), nullable=False),
    sa.Column('failure', sa.Boolean(), nullable=False),
    sa.Column('complete', sa.Boolean(), nullable=False),
    sa.Column('weekly', sa.Boolean(), nullable=False),
    sa.ForeignKeyConstraint(['admin_user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('admin_user_id')
    )
