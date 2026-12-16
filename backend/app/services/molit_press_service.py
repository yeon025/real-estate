"""국토교통부 보도자료 게시판(https://www.molit.go.kr/USR/NEWS/m_71/lst.jsp) 조회.

공식 OpenAPI가 없어(확인: 정책브리핑/국토부 보도자료 OpenAPI 미제공 또는 폐기) 공식 홈페이지의 게시판 검색을 쓴다.
- robots.txt는 /USR/NEWS/ 경로를 막지 않는다. 보도자료는 공공누리(공공저작물 자유이용허락) 표시 대상이다.
- 무리한 수집을 피하려고: 한 번에 목록 1페이지(10건)만, 상세 페이지는 상위 일부만, 요청 사이에 간격을 두고, 결과를 잠시 캐시한다.
- HTML 구조가 바뀌면 파싱이 깨질 수 있다 → 파싱 실패는 '결과 없음'이 아니라 오류(parse_error)로 구분해 돌려준다."""

import asyncio
import html
import re
import time

import httpx

from app.logging_util import log_api_call

BASE = "https://www.molit.go.kr"
LIST_URL = f"{BASE}/USR/NEWS/m_71/lst.jsp"
DETAIL_URL = f"{BASE}/USR/NEWS/m_71/dtl.jsp"
TITLE_LIST = "국토교통부 보도자료 목록"
TITLE_DETAIL = "국토교통부 보도자료 상세"

USER_AGENT = "APT-Analytics-PolicySearch/1.0 (low-rate; official press releases)"
REQUEST_INTERVAL_SEC = 0.3
CACHE_TTL_SEC = 600

# 게시판의 '분야' 검색 코드
SECTION_CODES = {
    "일반": "p_sec_1",
    "주택토지": "p_sec_2",
    "건설": "p_sec_3",
    "도로철도": "p_sec_4",
    "교통물류": "p_sec_5",
    "항공": "p_sec_7",
    "국토도시": "p_sec_9",
    "모빌리티자동차": "p_sec_12",
}
SECTION_NAMES = ("전체", *SECTION_CODES)

_cache: dict[str, tuple[float, dict]] = {}


def _cache_get(key: str) -> dict | None:
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < CACHE_TTL_SEC:
        return hit[1]
    return None


def _cache_put(key: str, value: dict) -> None:
    if len(_cache) > 200:
        _cache.clear()
    _cache[key] = (time.monotonic(), value)


def _text(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def parse_list(page: str) -> dict:
    """목록 HTML -> {"total": int|None, "items": [{"id","title","field","date","url"}]}. 결과 없음이면 items=[].
    표 구조를 찾지 못하면 ValueError(구조 변경 가능성)."""
    if "<table" not in page or "bd_tbl" not in page:
        raise ValueError("목록 표를 찾지 못했습니다.")
    total_match = re.search(r"전체\s*<strong>([\d,]+)</strong>\s*건", page)
    total = int(total_match.group(1).replace(",", "")) if total_match else None
    items = []
    for row in re.findall(r"<tr[^>]*>.*?</tr>", page, re.S):
        link = re.search(r'href="dtl\.jsp\?[^"]*?\bid=(\d+)', row)
        if not link:
            continue
        cells = [_text(c) for c in re.findall(r"<td[^>]*>.*?</td>", row, re.S)]
        if len(cells) < 4:
            continue
        # 번호, 제목, 분야, 등록일, 조회
        items.append(
            {
                "id": link.group(1),
                "title": cells[1],
                "field": cells[2],
                "date": cells[3],
                "url": f"{DETAIL_URL}?id={link.group(1)}",
            }
        )
    return {"total": total, "items": items}


def parse_detail(page: str) -> dict:
    """상세 HTML -> 제목/요약(부제 목록 원문)/담당부서/등록일/첨부파일. 못 찾은 값은 None.
    보도자료 본문은 대부분 첨부파일(hwpx/pdf)에만 있어, 페이지에 보이는 요약(부제)만 '요약'으로 쓴다."""
    block = re.search(r'<div class="bd_view">(.*)', page, re.S)
    if not block:
        raise ValueError("상세 영역을 찾지 못했습니다.")
    body = block.group(1)
    title = re.search(r"<h4>(.*?)</h4>", body, re.S)
    bullets_block = re.search(r'<ul class="bd_view_ul_lst">(.*?)</ul>', body, re.S)
    bullets = [_text(li) for li in re.findall(r"<li[^>]*>(.*?)</li>", bullets_block.group(1), re.S)] if bullets_block else []
    info = {}
    info_block = re.search(r'<ul class="bd_view_ul_info">(.*?)</ul>', body, re.S)
    if info_block:
        for li in re.findall(r"<li[^>]*>(.*?)</li>", info_block.group(1), re.S):
            key = re.search(r"<strong>(.*?)</strong>", li, re.S)
            val = re.search(r"</strong>\s*<span>(.*?)</span>", li, re.S)
            if key and val:
                info[_text(key.group(1))] = _text(val.group(1))
    attachments = [
        {"name": _text(name), "url": BASE + href.replace("&amp;", "&")}
        for href, name in re.findall(r'<a href="(/portal/common/download/[^"]+)"[^>]*>(.*?)</a>', body, re.S)
        if _text(name)
    ]
    return {
        "title": _text(title.group(1)) if title else None,
        "summary_points": [b for b in bullets if b],
        "department": info.get("담당부서") or None,
        "registered_at": info.get("등록일") or None,
        "attachments": attachments,
    }


class MolitSession:
    """같은 쿠키 세션으로 순차 호출하고, 요청 사이에 간격을 둔다.
    사이트가 첫 요청에 307 + 쿠키를 주고 같은 주소로 되돌려 보내므로 쿠키를 유지하며 리다이렉트를 따라간다."""

    def __init__(self, client: httpx.AsyncClient | None = None):
        self._client = client
        self._owns = client is None
        self._last = 0.0
        self.requests = 0  # 실제로 나간 HTTP 요청 수(캐시 적중은 제외)

    async def __aenter__(self):
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=10, follow_redirects=True, headers={"User-Agent": USER_AGENT})
        return self

    async def __aexit__(self, *exc):
        if self._owns and self._client is not None:
            await self._client.aclose()

    async def _wait(self) -> None:
        gap = REQUEST_INTERVAL_SEC - (time.monotonic() - self._last)
        if self._last and gap > 0:
            await asyncio.sleep(gap)
        self._last = time.monotonic()
        self.requests += 1

    async def search_list(self, keyword: str | None, start_date: str, end_date: str, section: str | None = None) -> dict:
        """목록 1페이지(최신순 최대 10건). start_date/end_date는 YYYY-MM-DD."""
        form = {"flag": "I", "search_regdate_s": start_date, "search_regdate_e": end_date}
        if section and section in SECTION_CODES:
            form["search_section"] = SECTION_CODES[section]
        if keyword:
            form["srch_usr_titl"] = "Y"
            form["searchWord"] = keyword

        key = "list|" + "|".join(f"{k}={v}" for k, v in sorted(form.items()))
        cached = _cache_get(key)
        if cached:
            return cached

        await self._wait()
        begin = time.perf_counter()
        try:
            response = await self._client.post(LIST_URL, data=form)
        except httpx.RequestError as exc:
            log_api_call(TITLE_LIST, duration_ms=round((time.perf_counter() - begin) * 1000), error=type(exc).__name__)
            return {"ok": False, "error": "connection_error", "detail": type(exc).__name__}
        duration_ms = round((time.perf_counter() - begin) * 1000)

        if response.status_code != 200:
            log_api_call(TITLE_LIST, status_code=response.status_code, duration_ms=duration_ms, error=f"HTTP {response.status_code}")
            return {"ok": False, "error": "http_error", "status_code": response.status_code}
        try:
            parsed = parse_list(response.text)
        except ValueError as exc:
            log_api_call(TITLE_LIST, status_code=200, duration_ms=duration_ms, error=f"parse_error: {exc}")
            return {"ok": False, "error": "parse_error", "detail": str(exc)}

        log_api_call(TITLE_LIST, status_code=200, duration_ms=duration_ms)
        result = {"ok": True, **parsed}
        _cache_put(key, result)
        return result

    async def fetch_detail(self, press_id: str) -> dict:
        key = f"detail|{press_id}"
        cached = _cache_get(key)
        if cached:
            return cached

        await self._wait()
        begin = time.perf_counter()
        try:
            response = await self._client.get(DETAIL_URL, params={"id": press_id})
        except httpx.RequestError as exc:
            log_api_call(TITLE_DETAIL, duration_ms=round((time.perf_counter() - begin) * 1000), error=type(exc).__name__)
            return {"ok": False, "error": "connection_error"}
        duration_ms = round((time.perf_counter() - begin) * 1000)

        if response.status_code != 200:
            log_api_call(TITLE_DETAIL, status_code=response.status_code, duration_ms=duration_ms, error=f"HTTP {response.status_code}")
            return {"ok": False, "error": "http_error", "status_code": response.status_code}
        try:
            parsed = parse_detail(response.text)
        except ValueError as exc:
            log_api_call(TITLE_DETAIL, status_code=200, duration_ms=duration_ms, error=f"parse_error: {exc}")
            return {"ok": False, "error": "parse_error"}
        log_api_call(TITLE_DETAIL, status_code=200, duration_ms=duration_ms)
        result = {"ok": True, **parsed}
        _cache_put(key, result)
        return result
