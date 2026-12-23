"""drop sale/rent_transactions.raw_response (정규화 컬럼과 중복되는 저장분 제거)

raw_response에는 원본 API 응답이 아니라 정규화된 항목(이미 개별 컬럼으로 저장된 값)이 한 번 더
들어 있었다. 행당 약 300B로 두 테이블 합쳐 200MB 이상을 차지해 Supabase 무료 플랜 용량을
압박했다. 값을 읽는 코드는 없다.

주의: 컬럼을 drop해도 디스크는 바로 줄지 않는다 (기존 행에 값이 남아 있음). 운영에서는 배포 후
VACUUM FULL로 테이블을 다시 써야 용량이 반환된다 (sale -> rent 순서 권장).

Revision ID: d4e8b2a7c1f5
Revises: 04092c0ce8d5
Create Date: 2026-12-23 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd4e8b2a7c1f5'
down_revision: Union[str, Sequence[str], None] = '04092c0ce8d5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_column('sale_transactions', 'raw_response')
    op.drop_column('rent_transactions', 'raw_response')


def downgrade() -> None:
    """Downgrade schema. 값은 복구되지 않으며 빈 객체로 채워진다."""
    for table in ('rent_transactions', 'sale_transactions'):
        op.add_column(table, sa.Column('raw_response', sa.JSON(), nullable=False, server_default=sa.text("'{}'")))
        op.alter_column(table, 'raw_response', server_default=None)
