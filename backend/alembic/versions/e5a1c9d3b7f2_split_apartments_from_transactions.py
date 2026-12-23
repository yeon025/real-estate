"""거래 테이블에서 건물 정보를 apartments로 분리 (용량 절감)

sale/rent_transactions는 거래마다 건물 정보(건물명, 법정동, 지번, 준공연도, apt_seq, 단지 연결)를
반복 저장해 행당 약 60B를 낭비했고, sale의 자연키 인덱스는 건물명 같은 긴 문자열 때문에 행당 약 100B였다.
건물은 수백 개인데 거래는 수십만 행이다. 건물 정보를 apartments에 한 번만 두고 거래에는 apartment_id만 남긴다.

식별 규칙은 기존 자연키와 같게 유지한다 (재수집 시 중복이 생기지 않도록):
  - 전월세: apt_seq가 있으면 apt_seq로 건물을 식별 (기존 자연키가 apt_seq 기준이었다)
  - 그 외(매매 전부, apt_seq 없는 전월세): (sgg_cd, umd_nm, jibun, apt_nm)으로 식별, apt_seq = ''

주의:
  - 한 apt_seq에 이름이 여러 개면(건물명 변경) 가장 최근 행(id가 가장 큰 행)의 정보를 건물 정보로 쓴다.
  - 새 자연키에서 NULL이 ''로 합쳐지며 생기는 중복 행은 가장 오래된 행만 남기고 지운다 (floor가 NULL인 행은
    원래부터 유니크 비교에서 제외되므로 건드리지 않는다).
  - 컬럼을 drop해도 디스크는 바로 줄지 않는다. 배포 후 VACUUM FULL(sale -> rent 순서)로 반환해야 한다.
  - downgrade는 구조를 되돌리지만, apt_seq가 같은 건물의 옛 이름 같은 '행별 건물 정보'는 복구되지 않는다.

Revision ID: e5a1c9d3b7f2
Revises: d4e8b2a7c1f5
Create Date: 2026-12-23 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e5a1c9d3b7f2'
down_revision: Union[str, Sequence[str], None] = 'd4e8b2a7c1f5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'apartments',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('apt_seq', sa.String(length=50), server_default='', nullable=False),
        sa.Column('sgg_cd', sa.String(length=5), nullable=False),
        sa.Column('umd_nm', sa.String(length=100), server_default='', nullable=False),
        sa.Column('jibun', sa.String(length=50), server_default='', nullable=False),
        sa.Column('apt_nm', sa.String(length=200), nullable=False),
        sa.Column('build_year', sa.Integer(), nullable=True),
        sa.Column('complex_id', sa.String(length=32), nullable=True),
        sa.ForeignKeyConstraint(['complex_id'], ['complexes.kapt_code']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('uq_apartments_seq', 'apartments', ['apt_seq'], unique=True, postgresql_where=sa.text("apt_seq <> ''"))
    op.create_index(
        'uq_apartments_name', 'apartments', ['sgg_cd', 'umd_nm', 'jibun', 'apt_nm'],
        unique=True, postgresql_where=sa.text("apt_seq = ''"),
    )
    op.create_index('ix_apartments_complex_id', 'apartments', ['complex_id'])

    # --- 건물 이관 ---
    # 매매: (시군구, 법정동, 지번, 건물명) 단위. 단지 연결은 값이 있는 것 중 최근 행을 따른다.
    op.execute(
        """
        INSERT INTO apartments (apt_seq, sgg_cd, umd_nm, jibun, apt_nm, build_year, complex_id)
        SELECT '', sgg_cd, coalesce(umd_nm, ''), coalesce(jibun, ''), apt_nm,
               max(build_year),
               (array_agg(complex_id ORDER BY (complex_id IS NULL), id DESC))[1]
        FROM sale_transactions
        GROUP BY sgg_cd, coalesce(umd_nm, ''), coalesce(jibun, ''), apt_nm
        """
    )
    # 전월세 중 apt_seq가 있는 것: apt_seq 단위. 정보는 가장 최근 행 기준.
    op.execute(
        """
        INSERT INTO apartments (apt_seq, sgg_cd, umd_nm, jibun, apt_nm, build_year, complex_id)
        SELECT apt_seq,
               (array_agg(sgg_cd ORDER BY id DESC))[1],
               (array_agg(coalesce(umd_nm, '') ORDER BY id DESC))[1],
               (array_agg(coalesce(jibun, '') ORDER BY id DESC))[1],
               (array_agg(apt_nm ORDER BY id DESC))[1],
               max(build_year),
               (array_agg(complex_id ORDER BY (complex_id IS NULL), id DESC))[1]
        FROM rent_transactions
        WHERE apt_seq IS NOT NULL AND apt_seq <> ''
        GROUP BY apt_seq
        """
    )
    # 전월세 중 apt_seq가 없는 것: 매매와 같은 방식. 이미 있는 건물(같은 이름/주소)이면 그대로 쓴다.
    op.execute(
        """
        INSERT INTO apartments (apt_seq, sgg_cd, umd_nm, jibun, apt_nm, build_year, complex_id)
        SELECT '', sgg_cd, coalesce(umd_nm, ''), coalesce(jibun, ''), apt_nm,
               max(build_year),
               (array_agg(complex_id ORDER BY (complex_id IS NULL), id DESC))[1]
        FROM rent_transactions
        WHERE apt_seq IS NULL OR apt_seq = ''
        GROUP BY sgg_cd, coalesce(umd_nm, ''), coalesce(jibun, ''), apt_nm
        ON CONFLICT (sgg_cd, umd_nm, jibun, apt_nm) WHERE apt_seq = '' DO NOTHING
        """
    )

    # --- 거래에 apartment_id 연결 ---
    op.add_column('sale_transactions', sa.Column('apartment_id', sa.Integer(), nullable=True))
    op.add_column('rent_transactions', sa.Column('apartment_id', sa.Integer(), nullable=True))
    op.execute(
        """
        UPDATE sale_transactions t SET apartment_id = a.id
        FROM apartments a
        WHERE a.apt_seq = '' AND a.sgg_cd = t.sgg_cd AND a.umd_nm = coalesce(t.umd_nm, '')
          AND a.jibun = coalesce(t.jibun, '') AND a.apt_nm = t.apt_nm
        """
    )
    op.execute(
        """
        UPDATE rent_transactions t SET apartment_id = a.id
        FROM apartments a
        WHERE t.apt_seq IS NOT NULL AND t.apt_seq <> '' AND a.apt_seq = t.apt_seq
        """
    )
    op.execute(
        """
        UPDATE rent_transactions t SET apartment_id = a.id
        FROM apartments a
        WHERE (t.apt_seq IS NULL OR t.apt_seq = '') AND a.apt_seq = '' AND a.sgg_cd = t.sgg_cd
          AND a.umd_nm = coalesce(t.umd_nm, '') AND a.jibun = coalesce(t.jibun, '') AND a.apt_nm = t.apt_nm
        """
    )
    for table in ('sale_transactions', 'rent_transactions'):
        missing = op.get_bind().execute(sa.text(f"SELECT count(*) FROM {table} WHERE apartment_id IS NULL")).scalar_one()
        if missing:
            raise RuntimeError(f"{table}: 건물에 연결되지 않은 거래가 {missing}건 있어 마이그레이션을 중단합니다.")

    # --- 새 자연키 기준으로 합쳐지는 중복 제거 (NULL -> '' 정규화로 생긴 것만 해당) ---
    op.execute(
        """
        DELETE FROM sale_transactions t USING sale_transactions d
        WHERE d.id < t.id AND d.apartment_id = t.apartment_id AND d.floor = t.floor
          AND d.deal_year = t.deal_year AND d.deal_month = t.deal_month AND d.deal_day = t.deal_day
          AND d.deal_amount = t.deal_amount
        """
    )
    op.execute(
        """
        DELETE FROM rent_transactions t USING rent_transactions d
        WHERE d.id < t.id AND d.apartment_id = t.apartment_id AND d.floor = t.floor
          AND d.deal_year = t.deal_year AND d.deal_month = t.deal_month AND d.deal_day = t.deal_day
          AND d.deposit = t.deposit AND d.monthly_rent = t.monthly_rent
        """
    )

    # --- 구조 교체: 옛 자연키/컬럼 제거, 새 자연키 추가 ---
    op.drop_constraint('uq_sale_natural_key', 'sale_transactions', type_='unique')
    op.drop_constraint('uq_rent_natural_key', 'rent_transactions', type_='unique')
    for column in ('complex_id', 'apt_nm', 'umd_nm', 'jibun', 'build_year'):
        op.drop_column('sale_transactions', column)
    for column in ('complex_id', 'apt_seq', 'apt_nm', 'umd_nm', 'jibun', 'build_year'):
        op.drop_column('rent_transactions', column)
    for table in ('sale_transactions', 'rent_transactions'):
        op.alter_column(table, 'apartment_id', nullable=False)
        op.create_foreign_key(f'{table}_apartment_id_fkey', table, 'apartments', ['apartment_id'], ['id'])
    op.create_unique_constraint(
        'uq_sale_natural_key', 'sale_transactions',
        ['apartment_id', 'floor', 'deal_year', 'deal_month', 'deal_day', 'deal_amount'],
    )
    op.create_unique_constraint(
        'uq_rent_natural_key', 'rent_transactions',
        ['apartment_id', 'floor', 'deal_year', 'deal_month', 'deal_day', 'deposit', 'monthly_rent'],
    )


def downgrade() -> None:
    """Downgrade schema. 행별 건물 정보는 건물(apartments)의 현재 값으로 채워진다."""
    for table in ('sale_transactions', 'rent_transactions'):
        op.add_column(table, sa.Column('complex_id', sa.String(length=32), nullable=True))
        op.add_column(table, sa.Column('apt_nm', sa.String(length=200), nullable=True))
        op.add_column(table, sa.Column('umd_nm', sa.String(length=100), nullable=True))
        op.add_column(table, sa.Column('jibun', sa.String(length=50), nullable=True))
        op.add_column(table, sa.Column('build_year', sa.Integer(), nullable=True))
    op.add_column('rent_transactions', sa.Column('apt_seq', sa.String(length=50), nullable=True))

    for table in ('sale_transactions', 'rent_transactions'):
        op.execute(
            f"""
            UPDATE {table} t SET complex_id = a.complex_id, apt_nm = a.apt_nm, umd_nm = nullif(a.umd_nm, ''),
                jibun = nullif(a.jibun, ''), build_year = a.build_year
            FROM apartments a WHERE a.id = t.apartment_id
            """
        )
    op.execute(
        """
        UPDATE rent_transactions t SET apt_seq = nullif(a.apt_seq, '')
        FROM apartments a WHERE a.id = t.apartment_id
        """
    )

    op.drop_constraint('uq_sale_natural_key', 'sale_transactions', type_='unique')
    op.drop_constraint('uq_rent_natural_key', 'rent_transactions', type_='unique')
    for table in ('sale_transactions', 'rent_transactions'):
        op.alter_column(table, 'apt_nm', nullable=False)
        op.create_foreign_key(f'{table}_complex_id_fkey', table, 'complexes', ['complex_id'], ['kapt_code'])
        op.drop_constraint(f'{table}_apartment_id_fkey', table, type_='foreignkey')
        op.drop_column(table, 'apartment_id')
    op.create_unique_constraint(
        'uq_sale_natural_key', 'sale_transactions',
        ['sgg_cd', 'umd_nm', 'jibun', 'apt_nm', 'floor', 'deal_year', 'deal_month', 'deal_day', 'deal_amount'],
    )
    op.create_unique_constraint(
        'uq_rent_natural_key', 'rent_transactions',
        ['apt_seq', 'floor', 'deal_year', 'deal_month', 'deal_day', 'deposit', 'monthly_rent'],
    )
    op.drop_table('apartments')
