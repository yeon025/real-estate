"""add rematch job kind

Revision ID: a6eeb6e4623f
Revises: 7f3b9c2e1a6d
Create Date: 2026-12-16 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'a6eeb6e4623f'
down_revision: Union[str, Sequence[str], None] = '7f3b9c2e1a6d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 미매칭 거래를 외부 API 재호출 없이 DB 안에서만 재매칭하는 새 job kind 허용.
    op.drop_constraint('ck_job_kind', 'collection_jobs', type_='check')
    op.create_check_constraint(
        'ck_job_kind', 'collection_jobs',
        "kind IN ('sale','rent','complex_list','complex_info','official_price','rematch')",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('ck_job_kind', 'collection_jobs', type_='check')
    op.create_check_constraint(
        'ck_job_kind', 'collection_jobs',
        "kind IN ('sale','rent','complex_list','complex_info','official_price')",
    )
