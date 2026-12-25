"""drop sale/rent_transactions.source_job_id (쓰기만 하고 읽지 않는 컬럼 제거)

apply()가 거래를 저장할 때마다 어느 collection_jobs에서 들어왔는지 source_job_id에 같이
적어뒀지만, 이 값을 다시 읽어서 쓰는 코드가 어디에도 없었다 (라우터/프론트/테스트 전부 미사용).
surrogate id를 뺀 것과 같은 이유로, 참조되지 않는 채 행마다 8B(+ FK 제약 체크 비용)만 차지하고
있었다.

주의:
  - 컬럼을 drop해도 디스크는 바로 줄지 않는다. 배포 후 VACUUM FULL(sale -> rent 순서)로 반환해야 한다.
  - downgrade는 컬럼 구조만 복구하며, 어느 job에서 들어왔는지 값 자체는 복구되지 않는다.

Revision ID: a1f4e9c7b2d8
Revises: b7e4f0c82a93
Create Date: 2026-12-25 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1f4e9c7b2d8'
down_revision: Union[str, Sequence[str], None] = 'b7e4f0c82a93'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_column('sale_transactions', 'source_job_id')
    op.drop_column('rent_transactions', 'source_job_id')


def downgrade() -> None:
    """Downgrade schema. 값은 복구되지 않으며 NULL로 채워진다."""
    op.add_column('sale_transactions', sa.Column('source_job_id', sa.BigInteger(), nullable=True))
    op.add_column('rent_transactions', sa.Column('source_job_id', sa.BigInteger(), nullable=True))
    op.create_foreign_key(
        'sale_transactions_source_job_id_fkey', 'sale_transactions', 'collection_jobs', ['source_job_id'], ['id'],
    )
    op.create_foreign_key(
        'rent_transactions_source_job_id_fkey', 'rent_transactions', 'collection_jobs', ['source_job_id'], ['id'],
    )
