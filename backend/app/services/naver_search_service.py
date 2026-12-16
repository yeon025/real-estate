import time

import httpx

from app.config import settings
from app.logging_util import log_api_call

# 2026-07-31부터 네이버 검색 API는 NAVER API HUB(NCP API Gateway)로 이관되었다.
# 인증 헤더도 X-Naver-Client-Id/Secret 이 아니라 X-NCP-APIGW-API-KEY-ID/KEY 를 쓴다.
NEWS_URL = "https://naverapihub.apigw.ntruss.com/search/v1/news"
WEB_URL = "https://naverapihub.apigw.ntruss.com/search/v1/webkr"
TITLE_NEWS = "네이버 뉴스 검색"
TITLE_WEB = "네이버 웹문서 검색"

# display 최대 100, start 최대 1000. 날짜 범위 파라미터는 없다(정렬은 sim/date).
MAX_DISPLAY = 100


async def _call(url: str, title: str, query: str, display: int, start: int, sort: str | None) -> dict:
    if not settings.NAVER_CLIENT_ID or not settings.NAVER_CLIENT_SECRET:
        return {"ok": False, "error": "not_configured", "detail": "NAVER_CLIENT_ID/NAVER_CLIENT_SECRET이 설정되지 않았습니다."}

    params = {"query": query, "display": min(display, MAX_DISPLAY), "start": start}
    if sort:
        params["sort"] = sort
    headers = {"X-NCP-APIGW-API-KEY-ID": settings.NAVER_CLIENT_ID, "X-NCP-APIGW-API-KEY": settings.NAVER_CLIENT_SECRET}

    begin = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(url, params=params, headers=headers)
    except httpx.RequestError as exc:
        log_api_call(title, duration_ms=round((time.perf_counter() - begin) * 1000), error=type(exc).__name__)
        return {"ok": False, "error": "connection_error", "detail": type(exc).__name__}
    duration_ms = round((time.perf_counter() - begin) * 1000)

    if response.status_code != 200:
        log_api_call(title, status_code=response.status_code, duration_ms=duration_ms, error=f"HTTP {response.status_code}")
        return {"ok": False, "error": "http_error", "status_code": response.status_code, "detail": response.text[:200]}
    try:
        payload = response.json()
    except ValueError:
        log_api_call(title, status_code=200, duration_ms=duration_ms, error="invalid JSON")
        return {"ok": False, "error": "invalid_response", "detail": "JSON 파싱 실패"}

    log_api_call(title, status_code=200, duration_ms=duration_ms)
    return {"ok": True, "items": payload.get("items") or [], "total": payload.get("total")}


async def search_news(query: str, display: int = 100, start: int = 1, sort: str = "date") -> dict:
    return await _call(NEWS_URL, TITLE_NEWS, query, display, start, sort)


async def search_web(query: str, display: int = 100, start: int = 1) -> dict:
    return await _call(WEB_URL, TITLE_WEB, query, display, start, None)
