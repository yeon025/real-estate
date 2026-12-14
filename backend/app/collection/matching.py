"""매매/전월세 거래를 complexes와 연결하는 유일한 규칙: '같은 시군구코드 + 완전히 같은 이름'이고
그 조합으로 complexes에 정확히 하나만 걸릴 때만 연결한다. 그 외(0개 또는 2개 이상 매칭)는
전부 complex_id = None으로 남긴다 - 다른 단지를 임의로 연결하지 않기 위함이다.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Complex


async def match_complex_id(db: AsyncSession, *, sgg_cd: str | None, apt_nm: str) -> str | None:
    if not sgg_cd or not apt_nm:
        return None
    result = await db.execute(
        select(Complex.kapt_code).where(Complex.sigungu_code == sgg_cd, Complex.name == apt_nm)
    )
    rows = result.scalars().all()
    if len(rows) == 1:
        return rows[0]
    return None
