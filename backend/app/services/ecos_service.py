import time

import httpx

from app.config import settings
from app.logging_util import log_api_call

BASE_URL = "https://ecos.bok.or.kr/api/StatisticSearch"
TITLE = "한국은행 ECOS 통계 조회"
MAX_ROWS = 1000


async def get_statistic(stat_code: str, cycle: str, start: str, end: str, item_code: str) -> dict:
    """ECOS StatisticSearch. 인증키가 URL 경로에 들어가므로 URL/예외 메시지를 로그에 남기지 않는다."""
    if not settings.ECOS_API_KEY:
        return {"ok": False, "error": "not_configured", "detail": "ECOS_API_KEY가 설정되지 않았습니다."}

    url = f"{BASE_URL}/{settings.ECOS_API_KEY}/json/kr/1/{MAX_ROWS}/{stat_code}/{cycle}/{start}/{end}/{item_code}"
    begin = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(url)
    except httpx.RequestError as exc:
        log_api_call(TITLE, duration_ms=round((time.perf_counter() - begin) * 1000), error=type(exc).__name__)
        return {"ok": False, "error": "connection_error", "detail": type(exc).__name__}
    duration_ms = round((time.perf_counter() - begin) * 1000)

    if response.status_code != 200:
        log_api_call(TITLE, status_code=response.status_code, duration_ms=duration_ms, error=f"HTTP {response.status_code}")
        return {"ok": False, "error": "http_error", "status_code": response.status_code}
    try:
        payload = response.json()
    except ValueError:
        log_api_call(TITLE, status_code=200, duration_ms=duration_ms, error="invalid JSON")
        return {"ok": False, "error": "invalid_response", "detail": "JSON 파싱 실패"}

    result = payload.get("RESULT")
    if result:  # 오류/데이터 없음 응답: {"RESULT": {"CODE": "INFO-200", "MESSAGE": "..."}}
        code = result.get("CODE", "")
        if code == "INFO-200":  # 해당하는 데이터가 없음 - API 호출 자체는 성공
            log_api_call(TITLE, status_code=200, duration_ms=duration_ms)
            return {"ok": True, "rows": []}
        log_api_call(TITLE, status_code=200, duration_ms=duration_ms, error=f"ECOS {code}")
        return {"ok": False, "error": "api_error", "code": code, "detail": result.get("MESSAGE")}

    rows = (payload.get("StatisticSearch") or {}).get("row") or []
    log_api_call(TITLE, status_code=200, duration_ms=duration_ms)
    return {"ok": True, "rows": rows}
