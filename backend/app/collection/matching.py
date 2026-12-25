"""매매/전월세 거래를 complexes와 연결하는 규칙: 같은 시군구코드 안에서 ① 법정동+지번 주소가
일치하는 단지를 먼저 찾고, 정확히 하나만 걸리면 그걸로 연결한다. 주소로 못 찾으면(단지상세를
아직 수집하지 않아 address가 비어 있거나, 주소가 여러 단지에 걸쳐 겹치는 경우) ② 정규화한
이름이 일치하는 단지로 한 번 더 시도한다. 둘 다 0개 또는 2개 이상 매칭되면 전부
complex_id = None으로 남긴다 - 다른 단지를 임의로 연결하지 않기 위함이다.

재건축 단지는 K-apt 단지상세의 address가 구(舊)건물 철거 당시의 지번을 그대로 물려받은 채
등록되는 경우가 있다(예: 고덕그라시움의 address가 실거래가 지번 "693"이 아니라 철거된
고덕주공2단지의 옛 지번으로 돼 있던 사례). 이런 경우 주소 매칭이 신축 단지의 kapt_code로
엉뚱하게 걸려 구건물의 과거 실거래가 전체가 신축 단지에 섞여버린다. 거래의 준공연도
(build_year)가 주어지면, 주소 매칭 결과의 공식 준공일(Complex.built_date) 연도와 10년 넘게
차이 날 때 그 주소 매칭을 버리고 이름 매칭으로 넘어가 이 문제를 막는다. build_year가 없으면
기존처럼 주소 매칭을 그대로 신뢰한다.

이름 매칭만으로는 표기 차이를 못 따라잡는 경우가 많다(예: "LIG건영강동리가" vs 실거래가의
"LIGA"처럼 아예 다른 표기, "강동롯데캐슬퍼스트아파트" vs "롯데캐슬퍼스트"처럼 지역명 접두어
차이). 반면 법정동+지번은 건물의 물리적 위치 그 자체라 이름이 아무리 달라도 흔들리지 않는다.
국토부 실거래가 API는 umdNm(법정동명)+jibun(지번)을 이미 주는데(normalize_sale_item/
normalize_rent_item 참고), K-apt 쪽은 단지목록(complex_list) 자체에는 주소가 없고
단지상세(complex_info)를 수집해야만 Complex.address가 채워진다 - 그래서 주소 매칭은 어디까지나
"가능하면 우선 시도"이고, 안 되면 아래 이름 정규화 매칭으로 자연스럽게 넘어간다.

공백과 "아파트"/"단지" 접미사를 지운 뒤 비교해 흔한 표기 차이를 흡수한다(예: "고덕아르테온"
vs "고덕 아르테온 아파트"). 정규화 후에도 둘 이상이 겹치면(예: "고덕현대" vs "고덕현대아파트"가
서로 다른 단지로 각각 등록된 경우) 기존과 동일하게 매칭을 보류한다.
"""

import re
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Complex

_NAME_SUFFIXES = ("아파트", "단지")

# "...강동구 둔촌동 630" 같은 지번주소에서 마지막으로 등장하는 (법정동명, 지번)을 뽑아낸다.
# 끝에 단지명이 덧붙어 있거나("450- 강동상떼빌"), 지번 뒤에 하이픈만 있고 숫자가 없는 경우도
# 실제 수집 데이터에서 확인됨 - 둘 다 자연스럽게 무시되도록 지번은 숫자(-숫자)? 패턴만 집는다.
_ADDR_RE = re.compile(r"([가-힣0-9]*(?:동|읍|면|리))\s+산?\s*(\d+(?:-\d+)?)")


def _normalize_name(name: str) -> str:
    normalized = re.sub(r"\s+", "", name)
    stripped = True
    while stripped:
        stripped = False
        for suffix in _NAME_SUFFIXES:
            if normalized.endswith(suffix) and len(normalized) > len(suffix):
                normalized = normalized[: -len(suffix)]
                stripped = True
    return normalized


def _extract_umd_jibun(address: str | None) -> tuple[str, str] | None:
    if not address:
        return None
    matches = _ADDR_RE.findall(address)
    if not matches:
        return None
    return matches[-1]


_MAX_BUILD_YEAR_GAP = 10


def _build_year_mismatch(build_year: int | None, built_date: date | None) -> bool:
    if build_year is None or built_date is None:
        return False
    return abs(build_year - built_date.year) > _MAX_BUILD_YEAR_GAP


async def match_complex_id(
    db: AsyncSession,
    *,
    sgg_cd: str | None,
    apt_nm: str,
    umd_nm: str | None = None,
    jibun: str | None = None,
    build_year: int | None = None,
    rows_cache: dict | None = None,
) -> str | None:
    """rows_cache를 넘기면 시군구(sgg_cd)별 단지 목록을 호출자 쪽에 캐싱해 재사용한다 - 한 번의
    적용 작업 안에서는 거의 항상 같은 시군구라, 건물마다 매번 다시 조회하면 동일한 쿼리를
    수백 번 반복하게 된다."""
    if not sgg_cd or not apt_nm:
        return None
    if rows_cache is not None and sgg_cd in rows_cache:
        rows = rows_cache[sgg_cd]
    else:
        result = await db.execute(
            select(Complex.kapt_code, Complex.name, Complex.address, Complex.built_date).where(
                Complex.sigungu_code == sgg_cd
            )
        )
        rows = result.all()
        if rows_cache is not None:
            rows_cache[sgg_cd] = rows

    if umd_nm and jibun:
        target_addr = (umd_nm, jibun)
        addr_matches = [
            (kapt_code, built_date)
            for kapt_code, _, address, built_date in rows
            if _extract_umd_jibun(address) == target_addr
        ]
        if len(addr_matches) == 1:
            kapt_code, built_date = addr_matches[0]
            if not _build_year_mismatch(build_year, built_date):
                return kapt_code

    target_name = _normalize_name(apt_nm)
    name_matches = [kapt_code for kapt_code, name, _, _ in rows if _normalize_name(name) == target_name]
    if len(name_matches) == 1:
        return name_matches[0]
    return None
