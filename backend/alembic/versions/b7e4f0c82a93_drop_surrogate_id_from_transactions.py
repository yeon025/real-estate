"""매매/전월세 거래 테이블의 surrogate id 제거, 자연키를 PK로 승격 (용량 절감)

sale_transactions/rent_transactions는 지금 유일성 제약이 두 벌 있었다: surrogate `id`(자동증가) PK와
그 전용 인덱스, 그리고 이미 있던 자연키 UNIQUE 제약(uq_sale_natural_key/uq_rent_natural_key)과 그 인덱스.
`id`는 FK로도, API 응답으로도 어디서도 참조되지 않는 채 공간만 차지하고 있었다(개발 DB 실측 기준
sale_transactions_pkey 8.6MB + id 컬럼 2.4MB, rent_transactions_pkey 19MB + id 컬럼 5.4MB,
합쳐서 테이블당 10~25% 수준). id와 그 전용 인덱스를 없애고, 기존 자연키 UNIQUE 제약을 그대로 PK로
승격시켜 인덱스를 하나만 남긴다.

PK 컬럼은 NULL을 허용하지 않으므로 floor를 NOT NULL로 먼저 바꾼다 (실데이터는 이미 전부 NOT NULL -
parsing.py에 floor가 없거나 비정상적인 값이면 반영 대상에서 제외하는 방어 로직을 같이 추가했다).

주의:
  - 컬럼을 drop해도 디스크는 바로 줄지 않는다. 배포 후 VACUUM FULL로 반환해야 한다.
  - ON CONFLICT 쪽 코드(app/collection/pipeline.py)가 참조하는 제약 이름이
    uq_sale_natural_key/uq_rent_natural_key에서 sale_transactions_pkey/rent_transactions_pkey로 바뀐다.

Revision ID: b7e4f0c82a93
Revises: a3c9f1d6e8b4
Create Date: 2026-12-24 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b7e4f0c82a93'
down_revision: Union[str, Sequence[str], None] = 'a3c9f1d6e8b4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_SALE_KEY = ['apartment_id', 'floor', 'deal_year', 'deal_month', 'deal_day', 'deal_amount']
_RENT_KEY = ['apartment_id', 'floor', 'deal_year', 'deal_month', 'deal_day', 'deposit', 'monthly_rent']


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column('sale_transactions', 'floor', nullable=False)
    op.alter_column('rent_transactions', 'floor', nullable=False)

    op.drop_constraint('sale_transactions_pkey', 'sale_transactions', type_='primary')
    op.drop_constraint('rent_transactions_pkey', 'rent_transactions', type_='primary')
    op.drop_column('sale_transactions', 'id')
    op.drop_column('rent_transactions', 'id')

    op.drop_constraint('uq_sale_natural_key', 'sale_transactions', type_='unique')
    op.drop_constraint('uq_rent_natural_key', 'rent_transactions', type_='unique')
    op.create_primary_key('sale_transactions_pkey', 'sale_transactions', _SALE_KEY)
    op.create_primary_key('rent_transactions_pkey', 'rent_transactions', _RENT_KEY)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('sale_transactions_pkey', 'sale_transactions', type_='primary')
    op.drop_constraint('rent_transactions_pkey', 'rent_transactions', type_='primary')
    op.create_unique_constraint('uq_sale_natural_key', 'sale_transactions', _SALE_KEY)
    op.create_unique_constraint('uq_rent_natural_key', 'rent_transactions', _RENT_KEY)

    for table in ('sale_transactions', 'rent_transactions'):
        op.add_column(table, sa.Column('id', sa.BigInteger(), nullable=True))
        op.execute(f"CREATE SEQUENCE IF NOT EXISTS {table}_id_seq OWNED BY {table}.id")
        op.execute(f"UPDATE {table} SET id = nextval('{table}_id_seq')")
        op.execute(f"ALTER TABLE {table} ALTER COLUMN id SET DEFAULT nextval('{table}_id_seq')")
        op.alter_column(table, 'id', nullable=False)
        op.create_primary_key(f'{table}_pkey', table, ['id'])

    op.alter_column('sale_transactions', 'floor', nullable=True)
    op.alter_column('rent_transactions', 'floor', nullable=True)
