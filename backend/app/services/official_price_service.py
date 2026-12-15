import asyncio
import re
import time

import httpx

from app.config import settings
from app.logging_util import log_api_call

URL = "https://api.vworld.kr/ned/data/getApartHousingPriceAttr"
TITLE = "브이월드 공동주택가격 속성정보 조회"
MAX_PRICE_PAGES = 30  # 한 번의 조회가 과도하게 많은 외부 API 호출을 하지 않도록 하는 안전장치

_PNU_TAIL_RE = re.compile(r"(산)\s*(\d+)(?:-(\d+))?\s*$|(\d+)(?:-(\d+))?\s*$")

# 브이월드가 제공하는 공식 샘플 코드(활용신청 상세 > 기능 테스트)로 확인된 요청 형태:
# key, domain, pnu, stdrYear, dongNm, hoNm, format, numOfRows, pageNo.
# 기존에는 domain/format/numOfRows/pageNo를 보내지 않아 INCORRECT_KEY가 났었다 -
# domain은 키 신청 시 등록한 사이트 URL과 정확히 일치해야 한다 (VWORLD_DOMAIN).


async def get_official_price(
    pnu: str,
    dong_nm: str | None = None,
    ho_nm: str | None = None,
    std_year: str | None = None,
    page_no: int = 1,
    num_of_rows: int = 1000,
) -> dict:
    params: dict[str, str] = {
        "key": settings.VWORLD_API_KEY,
        "domain": settings.VWORLD_DOMAIN,
        "pnu": pnu,
        "format": "json",
        "numOfRows": str(num_of_rows),
        "pageNo": str(page_no),
    }
    if dong_nm:
        params["dongNm"] = dong_nm
    if ho_nm:
        params["hoNm"] = ho_nm
    if std_year:
        params["stdrYear"] = std_year

    start = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(URL, params=params)
    except httpx.RequestError as exc:
        duration_ms = round((time.perf_counter() - start) * 1000)
        log_api_call(TITLE, duration_ms=duration_ms, error=exc)
        return {"ok": False, "error": "connection_error", "detail": str(exc)}
    duration_ms = round((time.perf_counter() - start) * 1000)

    parsed_json = None
    try:
        parsed_json = response.json()
    except ValueError:
        parsed_json = None

    log_api_call(TITLE, status_code=response.status_code, duration_ms=duration_ms)

    return {
        "ok": response.status_code == 200,
        "status_code": response.status_code,
        "content_type": response.headers.get("content-type"),
        "json": parsed_json,
        "raw": response.text,
    }


def derive_pnu(bjd_code: str | None, address: str | None) -> str | None:
    """단지의 법정동코드(10자리) + 주소 끝 지번으로 PNU(19자리)를 만든다 - 관리자 페이지의
    PNU 자동 입력에서 쓰던 것과 동일한 규칙(산/대지 구분 1자리 + 본번 4자리 + 부번 4자리)."""
    if not bjd_code or len(bjd_code) < 10 or not address:
        return None
    match = _PNU_TAIL_RE.search(address.strip())
    if not match:
        return None
    is_san = bool(match.group(1))
    bun = (match.group(2) if is_san else match.group(4)) or ""
    bu = (match.group(3) if is_san else match.group(5)) or "0"
    if not bun:
        return None
    return f"{bjd_code[:10]}{'2' if is_san else '1'}{bun.zfill(4)[-4:]}{bu.zfill(4)[-4:]}"


def _safe_int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


async def fetch_price_items(
    pnu: str, dong_nm: str | None = None, ho_nm: str | None = None, std_year: str | None = None
) -> list[dict] | None:
    """apartHousingPrices.field를 전부 모아서 반환한다. 1페이지보다 많으면 나머지 페이지를
    동시에 호출해 지연을 줄인다(브이월드는 페이지 번호만으로 상태 없이 조회되므로 안전함).
    공식 API 오류 응답(resultCode가 빈 문자열이 아님)이면 None을 반환한다."""
    first = await get_official_price(pnu, dong_nm, ho_nm, std_year, page_no=1, num_of_rows=1000)
    prices = (first.get("json") or {}).get("apartHousingPrices") or {}
    if prices.get("resultCode"):
        return None

    items = list(prices.get("field") or [])
    total_count = _safe_int(prices.get("totalCount"))
    if total_count is None or len(items) >= total_count:
        return items

    remaining_pages = min((total_count - 1) // 1000, MAX_PRICE_PAGES - 1)
    if remaining_pages <= 0:
        return items

    results = await asyncio.gather(
        *[
            get_official_price(pnu, dong_nm, ho_nm, std_year, page_no=p, num_of_rows=1000)
            for p in range(2, remaining_pages + 2)
        ]
    )
    for result in results:
        page_prices = (result.get("json") or {}).get("apartHousingPrices") or {}
        items.extend(page_prices.get("field") or [])
    return items
