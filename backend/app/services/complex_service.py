import time

import httpx

from app.config import settings
from app.logging_util import log_api_call

BASE_URL = "https://apis.data.go.kr/1613000/AptListService4"
TITLE = "국토교통부 공동주택 단지 목록제공 서비스"

# 실제 호출로 검증 완료 (resultCode 00, NORMAL SERVICE., 강남구 236개 단지 확인됨).
# sigunguCode는 LAWD_CD와 동일한 법정동코드 5자리 체계.
OPERATION = "getSigunguAptList4"


async def get_apartment_complexes(sigungu_code: str, page_no: int = 1, num_of_rows: int = 10) -> dict:
    query = (
        f"serviceKey={settings.MOLIT_SERVICE_KEY}"
        f"&sigunguCode={sigungu_code}"
        f"&pageNo={page_no}"
        f"&numOfRows={num_of_rows}"
    )
    url = f"{BASE_URL}/{OPERATION}?{query}"

    start = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(url)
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
