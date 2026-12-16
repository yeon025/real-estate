"""정책브리핑 정책뉴스 OpenAPI (공공데이터포털 15095335, 문화체육관광부). 공공누리 제1유형(출처표시).

제약(실제 호출로 확인):
- 파라미터는 serviceKey/startDate/endDate(YYYYMMDD)뿐이다. 키워드·부처·페이징 파라미터는 무시된다.
- 한 번에 최대 3일(양끝 포함)만 조회된다. 초과하면 HTTP 200 + resultMsg=THREE_DAYS_OVER_ERROR + 빈 결과가 온다.
→ 긴 기간은 3일 창으로 나눠 호출하되, 요청당 창 개수를 제한한다(MAX_WINDOWS). 키워드 필터는 호출한 쪽(로컬)에서 한다.
인증키가 URL에 들어가므로 URL/예외 메시지는 로그에 남기지 않는다."""

import asyncio
import html
import re
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta

import httpx

from app.config import settings
from app.logging_util import log_api_call

URL = "https://apis.data.go.kr/1371000/policyNewsService2/policyNewsList2"
TITLE = "정책브리핑 정책뉴스"
WINDOW_DAYS = 3  # API 제한 (양끝 포함)
MAX_WINDOWS = 10  # 요청 한 번이 보내는 최대 호출 수 -> 최대 30일
MAX_DAYS = WINDOW_DAYS * MAX_WINDOWS
CONCURRENCY = 3
CACHE_TTL_SEC = 600

_cache: dict[str, tuple[float, list[dict]]] = {}


def _text(fragment: str | None) -> str:
    if not fragment:
        return ""
    fragment = re.sub(r"<br\s*/?>|</p>", "\n", html.unescape(fragment), flags=re.I)
    return re.sub(r"[ \t ]+", " ", re.sub(r"<[^>]+>", " ", html.unescape(fragment))).strip()


def _lines(fragment: str | None) -> list[str]:
    return [ln.strip() for ln in _text(fragment).split("\n") if ln.strip()]


def _parse_approve_date(value: str | None) -> date | None:
    if not value:
        return None
    for fmt in ("%m/%d/%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(value.strip(), fmt).date()
        except ValueError:
            continue
    return None


def parse_response(xml_text: str) -> dict:
    """응답 XML -> {"ok": True, "items": [...]} 또는 {"ok": False, "error": ...}. 오류도 HTTP 200으로 오므로 resultCode/resultMsg를 본다."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return {"ok": False, "error": "invalid_response"}

    if root.tag not in ("response", "OpenAPI_ServiceResponse"):  # 점검 안내 HTML 등이 '기사 0건 성공'으로 처리되는 것을 막는다
        return {"ok": False, "error": "invalid_response"}

    # 게이트웨이 오류 형식: <OpenAPI_ServiceResponse><cmmMsgHeader><errMsg>..</errMsg><returnReasonCode>
    gateway = root.find(".//cmmMsgHeader")
    if gateway is not None:
        return {"ok": False, "error": "gateway_error", "code": gateway.findtext("returnReasonCode"), "detail": gateway.findtext("errMsg")}

    code, msg = (root.findtext(".//resultCode") or "").strip(), (root.findtext(".//resultMsg") or "").strip()
    if msg == "THREE_DAYS_OVER_ERROR":
        return {"ok": False, "error": "range_too_long"}
    if code not in ("0", "00", "") or (msg and msg != "NORMAL_SERVICE"):
        return {"ok": False, "error": "api_error", "code": code, "detail": msg}

    items = []
    for n in root.findall(".//NewsItem"):
        news_id = (n.findtext("NewsItemId") or "").strip()
        subtitles = [ln for tag in ("SubTitle1", "SubTitle2", "SubTitle3") for ln in _lines(n.findtext(tag))]
        items.append(
            {
                "id": news_id,
                "title": _text(n.findtext("Title")),
                "subtitles": subtitles,
                "body": _text(n.findtext("DataContents")),
                "approved": _parse_approve_date(n.findtext("ApproveDate")),
                "minister": (n.findtext("MinisterCode") or "").strip() or None,
                "url": re.sub(r"&call_from=\w+", "", (n.findtext("OriginalUrl") or "").strip()) or (f"https://www.korea.kr/news/policyNewsView.do?newsId={news_id}" if news_id else None),
            }
        )
    return {"ok": True, "items": items}


def split_windows(start: date, end: date) -> list[tuple[date, date]]:
    windows, cur = [], start
    while cur <= end:
        windows.append((cur, min(cur + timedelta(days=WINDOW_DAYS - 1), end)))
        cur += timedelta(days=WINDOW_DAYS)
    return windows


async def _fetch_window(client: httpx.AsyncClient, start: date, end: date) -> dict:
    key = f"{start:%Y%m%d}-{end:%Y%m%d}"
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < CACHE_TTL_SEC:
        return {"ok": True, "items": hit[1]}

    begin = time.perf_counter()
    try:
        # serviceKey는 '인코딩된' 키를 그대로 이어붙여야 한다(params=로 넣으면 %가 재인코딩된다).
        response = await client.get(f"{URL}?serviceKey={settings.MOLIT_SERVICE_KEY}&startDate={start:%Y%m%d}&endDate={end:%Y%m%d}")
    except httpx.RequestError as exc:
        log_api_call(TITLE, duration_ms=round((time.perf_counter() - begin) * 1000), error=type(exc).__name__)
        return {"ok": False, "error": "connection_error"}
    duration_ms = round((time.perf_counter() - begin) * 1000)

    parsed = parse_response(response.text)
    if response.status_code != 200 and parsed.get("error") != "gateway_error":
        log_api_call(TITLE, status_code=response.status_code, duration_ms=duration_ms, error=f"HTTP {response.status_code}")
        return {"ok": False, "error": "http_error", "status_code": response.status_code}
    if not parsed["ok"]:
        log_api_call(TITLE, status_code=response.status_code, duration_ms=duration_ms, error=f"{parsed['error']} {parsed.get('code') or ''}".strip())
        return parsed

    log_api_call(TITLE, status_code=200, duration_ms=duration_ms)
    if len(_cache) > 100:
        _cache.clear()
    _cache[key] = (time.monotonic(), parsed["items"])
    return parsed


async def fetch_range(start: date, end: date) -> dict:
    """start~end(양끝 포함, 최대 MAX_DAYS일)를 3일 창으로 나눠 조회한다. 일부 창이 실패해도 받은 것은 돌려주고 failed_windows로 알린다."""
    if not settings.MOLIT_SERVICE_KEY:
        return {"ok": False, "error": "not_configured"}
    if (end - start).days + 1 > MAX_DAYS:
        raise ValueError(f"조회 기간은 최대 {MAX_DAYS}일입니다.")

    windows = split_windows(start, end)
    sem = asyncio.Semaphore(CONCURRENCY)
    async with httpx.AsyncClient(timeout=15) as client:

        async def one(w):
            async with sem:
                return w, await _fetch_window(client, *w)

        results = await asyncio.gather(*(one(w) for w in windows))

    items, failed, errors = [], [], set()
    for (s, e), res in results:
        if res["ok"]:
            items.extend(res["items"])
        else:
            failed.append(f"{s}~{e}")
            errors.add(res["error"])
    if failed and not items and len(failed) == len(windows):
        return {"ok": False, "error": sorted(errors)[0], "failed_windows": failed, "requests": len(windows)}
    seen, unique = set(), []
    for it in items:  # 창 경계에서 같은 기사가 겹쳐 올 수 있어 id로 중복 제거
        if it["id"] and it["id"] in seen:
            continue
        seen.add(it["id"])
        unique.append(it)
    return {"ok": True, "items": unique, "failed_windows": failed, "requests": len(windows)}
