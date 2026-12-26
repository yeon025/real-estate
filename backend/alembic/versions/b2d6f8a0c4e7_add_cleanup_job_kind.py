"""add cleanup job kind

Revision ID: b2d6f8a0c4e7
Revises: a1f4e9c7b2d8
Create Date: 2026-12-26 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'b2d6f8a0c4e7'
down_revision: Union[str, Sequence[str], None] = 'a1f4e9c7b2d8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 구 단위로 단지에 매칭 안 된 거래/건물을 관리자가 직접 정리(삭제)하는 새 job kind 허용.
    op.drop_constraint('ck_job_kind', 'collection_jobs', type_='check')
    op.create_check_constraint(
        'ck_job_kind', 'collection_jobs',
        "kind IN ('sale','rent','complex_list','complex_info','official_price','rematch','cleanup')",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('ck_job_kind', 'collection_jobs', type_='check')
    op.create_check_constraint(
        'ck_job_kind', 'collection_jobs',
        "kind IN ('sale','rent','complex_list','complex_info','official_price','rematch')",
    )
