"""국토교통부 보도자료 게시판 파서/세션과 정책 텍스트 해석 규칙 테스트. 파서 픽스처는 실제 페이지에서 잘라낸 것이다."""

from datetime import date
from pathlib import Path

import httpx
import pytest

from app.analysis import policy_text
from app.services import molit_press_service as molit

FIX = Path(__file__).parent / "fixtures"
_REAL_CLIENT = httpx.AsyncClient


def _read(name: str) -> str:
    return (FIX / name).read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def _clear_cache():
    molit._cache.clear()
    yield
    molit._cache.clear()


def _session(handler):
    client = _REAL_CLIENT(transport=httpx.MockTransport(handler), follow_redirects=True)
    return molit.MolitSession(client=client)


# --- 파서 -------------------------------------------------------------------


def test_parse_list_extracts_rows_and_total():
    parsed = molit.parse_list(_read("molit_list.html"))
    assert parsed["total"] == 20 and len(parsed["items"]) == 10
    first = parsed["items"][0]
    assert first["field"] == "주택토지" and first["date"] == "2025-10-31"
    assert first["url"] == f"{molit.DETAIL_URL}?id={first['id']}"


def test_parse_list_empty_result():
    assert molit.parse_list(_read("molit_list_empty.html")) == {"total": 0, "items": []}


def test_parse_list_structure_change_is_an_error_not_empty():
    with pytest.raises(ValueError):
        molit.parse_list("<html><body>점검 중입니다</body></html>")


def test_parse_detail_extracts_summary_department_date():
    d = molit.parse_detail(_read("molit_detail.html"))
    assert d["title"] == "서울 3곳 도심 공공주택 복합지구 지정"
    assert d["summary_points"][0].startswith("상봉역·용마산역")
    assert d["department"] == "도심주택공급총괄과" and d["registered_at"] == "2025-10-30 11:00"
    assert d["attachments"] and d["attachments"][0]["url"].startswith("https://www.molit.go.kr/portal/common/download/")


def test_parse_detail_structure_change_is_an_error():
    with pytest.raises(ValueError):
        molit.parse_detail("<html></html>")


# --- 세션(HTTP mock) ---------------------------------------------------------


async def test_search_list_sends_form_fields_and_caches(monkeypatch):
    seen = []

    def handler(request: httpx.Request):
        seen.append(request.content.decode())
        return httpx.Response(200, text=_read("molit_list.html"))

    monkeypatch.setattr(molit, "REQUEST_INTERVAL_SEC", 0)
    async with _session(handler) as s:
        r1 = await s.search_list("주택", "2025-10-01", "2025-10-31", "주택토지")
        r2 = await s.search_list("주택", "2025-10-01", "2025-10-31", "주택토지")  # 캐시
        assert r1["ok"] and r2 == r1 and s.requests == 1
    assert len(seen) == 1
    body = seen[0]
    assert "searchWord=%EC%A3%BC%ED%83%9D" in body and "search_section=p_sec_2" in body
    assert "search_regdate_s=2025-10-01" in body and "search_regdate_e=2025-10-31" in body and "srch_usr_titl=Y" in body


async def test_search_list_error_variants(monkeypatch):
    monkeypatch.setattr(molit, "REQUEST_INTERVAL_SEC", 0)
    async with _session(lambda r: httpx.Response(503)) as s:
        assert (await s.search_list(None, "2025-01-01", "2025-01-31"))["error"] == "http_error"
    async with _session(lambda r: httpx.Response(200, text="<html>점검</html>")) as s:
        assert (await s.search_list(None, "2025-01-01", "2025-01-31"))["error"] == "parse_error"

    def boom(request):
        raise httpx.ConnectTimeout("t")

    async with _session(boom) as s:
        assert (await s.search_list(None, "2025-01-01", "2025-01-31"))["error"] == "connection_error"


async def test_fetch_detail_ok_and_http_error(monkeypatch):
    monkeypatch.setattr(molit, "REQUEST_INTERVAL_SEC", 0)
    async with _session(lambda r: httpx.Response(200, text=_read("molit_detail.html"))) as s:
        d = await s.fetch_detail("95091355")
        assert d["ok"] and d["department"] == "도심주택공급총괄과"
    molit._cache.clear()
    async with _session(lambda r: httpx.Response(500)) as s:
        assert (await s.fetch_detail("1"))["ok"] is False


async def test_requests_are_spaced_out(monkeypatch):
    monkeypatch.setattr(molit, "REQUEST_INTERVAL_SEC", 0.2)
    async with _session(lambda r: httpx.Response(200, text=_read("molit_detail.html"))) as s:
        import time

        t = time.monotonic()
        await s.fetch_detail("1")
        await s.fetch_detail("2")
        assert time.monotonic() - t >= 0.19  # 연속 요청 사이에 간격을 둔다


# --- 텍스트 해석 규칙 -------------------------------------------------------


@pytest.mark.parametrize(
    "text,expected",
    [
        ("2026.1.1. 시행", "2026-01-01"),
        ("2026년 3월 5일부터 시행", "2026-03-05"),
        ("시행일: 2026.7.1", "2026-07-01"),
        ("내년 1월 시행 예정", None),  # 연도가 없으면 추정하지 않는다
        ("10월 20일부터 적용", None),
        ("2026.2.30. 시행", None),  # 존재하지 않는 날짜
    ],
)
def test_extract_effective_date(text, expected):
    assert policy_text.extract_effective_date(text) == expected


def test_implementation_status_distinguishes_announcement_from_effect():
    today = date(2026, 6, 1)
    assert policy_text.implementation_status(None, today) == "unconfirmed"
    assert policy_text.implementation_status("2026-07-01", today) == "scheduled"
    assert policy_text.implementation_status("2026-01-01", today) == "effective_date_passed"


def test_region_logic():
    assert policy_text.split_complex_region("서울특별시 강동구 암사동 509") == ("서울", "강동구")
    assert policy_text.split_complex_region("충청북도 청주시 흥덕구 1") == ("충북", "청주시")
    assert policy_text.split_complex_region(None) == (None, None)
    assert policy_text.extract_target_regions("수도권 7곳 공급") == ["수도권"]
    assert policy_text.extract_target_regions("비수도권 미분양 대책") is None
    assert policy_text.extract_target_regions("공공 건설 현장 단속") is None  # 전국이라고 추정하지 않는다
    assert policy_text.region_match("서울 3곳", ["서울"], "서울", "강동구") == "matched"
    assert policy_text.region_match("강동구 재건축", None, "서울", "강동구") == "matched"
    assert policy_text.region_match("수도권 공급", ["수도권"], "서울", "강동구") == "matched"
    assert policy_text.region_match("전국 표준지", ["전국"], "부산", "해운대구") == "matched"
    assert policy_text.region_match("광주 협약", ["광주"], "서울", "강동구") == "not_matched"
    assert policy_text.region_match("일반 내용", None, "서울", "강동구") == "unknown"
    assert policy_text.region_match("서울 공급", ["서울"], None, None) == "unknown"
