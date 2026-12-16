"""정책브리핑 정책뉴스 API 연동 테스트. 네트워크는 쓰지 않는다(픽스처는 실제 응답에서 잘라낸 것)."""

import logging
from datetime import date
from pathlib import Path

import httpx
import pytest

from app.analysis import external_tools
from app.analysis.internal_data import ToolArgumentError
from app.config import settings
from app.services import policy_news_service as pn
from tests.analysis_helpers import molit_detail, molit_row, patch_molit

FIX = Path(__file__).parent / "fixtures"
_REAL_CLIENT = httpx.AsyncClient
ADDR = "서울특별시 강동구 암사동 509"


def _xml(name="policy_news.xml") -> str:
    return (FIX / name).read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def _clear_cache():
    pn._cache.clear()
    yield
    pn._cache.clear()


def _patch_http(monkeypatch, handler):
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: _REAL_CLIENT(transport=httpx.MockTransport(handler), **kw))


# --- 파서 -------------------------------------------------------------------


def test_parse_response_fields():
    r = pn.parse_response(_xml())
    assert r["ok"] and len(r["items"]) == 3
    item = next(i for i in r["items"] if "주택공급 통합지원센터" in i["title"])
    assert item["approved"] == date(2026, 12, 10)
    assert item["subtitles"][0].startswith("'제5차 주택공급 정례브리핑'")  # <br> 단위로 줄이 나뉘고 HTML이 제거됨
    assert len(item["subtitles"]) == 3 and "<" not in item["body"] and "&nbsp;" not in item["body"]
    assert item["url"] == "https://www.korea.kr/news/policyNewsView.do?newsId=148977663"  # call_from 제거
    assert item["minister"] is None  # 부처명이 비어 있으면 None으로 둔다(추정 안 함)


def test_parse_three_days_error_and_others():
    assert pn.parse_response(_xml("policy_news_3days_error.xml")) == {"ok": False, "error": "range_too_long"}
    gateway = "<OpenAPI_ServiceResponse><cmmMsgHeader><errMsg>NO_OPENAPI_SERVICE_ERROR</errMsg><returnReasonCode>12</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>"
    assert pn.parse_response(gateway)["error"] == "gateway_error"
    assert pn.parse_response("<html>점검</html>")["error"] == "invalid_response"
    api_err = "<response><header><resultCode>30</resultCode><resultMsg>SERVICE_KEY_IS_NOT_REGISTERED_ERROR</resultMsg></header></response>"
    assert pn.parse_response(api_err)["error"] == "api_error"


def test_split_windows_respects_three_day_limit():
    windows = pn.split_windows(date(2026, 12, 1), date(2026, 12, 8))
    assert windows == [(date(2026, 12, 1), date(2026, 12, 3)), (date(2026, 12, 4), date(2026, 12, 6)), (date(2026, 12, 7), date(2026, 12, 8))]
    assert all((e - s).days + 1 <= 3 for s, e in windows)
    assert len(pn.split_windows(date(2026, 11, 1), date(2026, 11, 30))) == pn.MAX_WINDOWS


# --- fetch_range (HTTP mock) -------------------------------------------------


async def test_fetch_range_calls_each_window_and_dedupes(monkeypatch):
    urls = []

    def handler(request: httpx.Request):
        urls.append(str(request.url))
        return httpx.Response(200, text=_xml())  # 모든 창이 같은 기사를 돌려줘도 id로 한 번만 남는다

    _patch_http(monkeypatch, handler)
    monkeypatch.setattr(settings, "MOLIT_SERVICE_KEY", "KEY%2Babc")
    r = await pn.fetch_range(date(2026, 12, 1), date(2026, 12, 8))
    assert r["ok"] and r["requests"] == 3 and len(urls) == 3 and len(r["items"]) == 3
    assert "startDate=20261201&endDate=20261203" in urls[0] and "serviceKey=KEY%2Babc" in urls[0]  # 인코딩된 키를 그대로 전달


async def test_fetch_range_rejects_too_long_period():
    with pytest.raises(ValueError):
        await pn.fetch_range(date(2026, 1, 1), date(2026, 3, 1))


async def test_fetch_range_partial_and_total_failure(monkeypatch):
    monkeypatch.setattr(settings, "MOLIT_SERVICE_KEY", "K")
    calls = {"n": 0}

    def flaky(request):
        calls["n"] += 1
        return httpx.Response(500) if "startDate=20261204" in str(request.url) else httpx.Response(200, text=_xml())

    _patch_http(monkeypatch, flaky)
    r = await pn.fetch_range(date(2026, 12, 1), date(2026, 12, 6))
    assert r["ok"] and r["failed_windows"] == ["2026-12-04~2026-12-06"] and len(r["items"]) == 3

    pn._cache.clear()
    _patch_http(monkeypatch, lambda req: httpx.Response(500))
    r = await pn.fetch_range(date(2026, 12, 1), date(2026, 12, 6))
    assert not r["ok"] and r["error"] == "http_error"


async def test_fetch_range_not_configured_and_cache(monkeypatch):
    monkeypatch.setattr(settings, "MOLIT_SERVICE_KEY", "")
    assert (await pn.fetch_range(date(2026, 12, 1), date(2026, 12, 3)))["error"] == "not_configured"

    monkeypatch.setattr(settings, "MOLIT_SERVICE_KEY", "K")
    hits = {"n": 0}

    def handler(request):
        hits["n"] += 1
        return httpx.Response(200, text=_xml())

    _patch_http(monkeypatch, handler)
    await pn.fetch_range(date(2026, 12, 1), date(2026, 12, 3))
    await pn.fetch_range(date(2026, 12, 1), date(2026, 12, 3))
    assert hits["n"] == 1  # 같은 창은 캐시


async def test_service_key_never_logged(monkeypatch, caplog):
    monkeypatch.setattr(settings, "MOLIT_SERVICE_KEY", "SUPERSECRETKEY")
    caplog.set_level(logging.DEBUG)

    def boom(request):
        raise httpx.ConnectError("failed " + str(request.url))

    _patch_http(monkeypatch, boom)
    r = await pn.fetch_range(date(2026, 12, 1), date(2026, 12, 3))
    assert not r["ok"] and r["error"] == "connection_error"
    assert "SUPERSECRETKEY" not in caplog.text and "SUPERSECRETKEY" not in str(r)


# --- search_policy 통합 ------------------------------------------------------


def _article(id_, title, body, *, subtitles=("부제 요약",), minister="국토교통부", approved=date(2026, 12, 10)):
    return {"id": id_, "title": title, "subtitles": list(subtitles), "body": body, "approved": approved, "minister": minister,
            "url": f"https://www.korea.kr/news/policyNewsView.do?newsId={id_}"}


def _patch_news(monkeypatch, items=None, *, error=None, failed=()):
    seen = {"ranges": []}

    async def fake(start, end):
        seen["ranges"].append((start, end))
        if error:
            return {"ok": False, "error": error, "requests": 1}
        return {"ok": True, "items": list(items or []), "failed_windows": list(failed), "requests": 2}

    monkeypatch.setattr(external_tools.policy_news_service, "fetch_range", fake)
    return seen


def _no_web(monkeypatch):
    calls = {"web": 0}

    async def web(query, display=100, start=1):
        calls["web"] += 1
        return {"ok": True, "items": []}

    async def news(query, display=100, start=1, sort="sim"):
        return {"ok": True, "items": []}

    monkeypatch.setattr(external_tools.naver_search_service, "search_web", web)
    monkeypatch.setattr(external_tools.naver_search_service, "search_news", news)
    return calls


async def test_around_date_scans_thirty_days_and_extracts_from_body(monkeypatch):
    patch_molit(monkeypatch, lists={})
    web = _no_web(monkeypatch)
    seen = _patch_news(
        monkeypatch,
        [
            _article("1", "주택담보대출 스트레스 DSR 3단계 시행", "금융위원회는 2026.7.1. 시행하는 스트레스 DSR을 발표했다. 수도권 주택담보대출이 대상이다.",
                     subtitles=("가계대출 관리 강화",), minister="금융위원회"),
            _article("2", "청년 일자리 지원", "일자리 정책"),
        ],
    )
    r = await external_tools.search_policy("주택담보대출 시행", around_date="2026-10-15", complex_address=ADDR)
    assert seen["ranges"] == [(date(2026, 9, 30), date(2026, 10, 29))]  # 전후 15일(30일)
    assert web["web"] == 0  # 정책뉴스를 쓸 수 있으면 웹 검색 보조는 쓰지 않는다
    item = r["items"][0]
    assert [i["title"] for i in r["items"]] == ["주택담보대출 스트레스 DSR 3단계 시행"]  # 무관한 기사는 로컬 필터로 제외
    assert item["organization"] == "금융위원회" and item["announced_at"] == "2026-12-10"
    assert item["effective_at"] == "2026-07-01"  # 본문에 연도까지 명시
    assert item["target_region"] == ["수도권"] and item["region_match"] == "matched"
    assert item["summary"] == "가계대출 관리 강화" and item["summary_basis"] == "official_article_subtitle"
    assert item["source_kind"] == "policy_briefing_news" and item["content_fetched"] is True
    assert item["source_url"].startswith("https://www.korea.kr/news/policyNewsView.do?newsId=1")
    assert any("정책뉴스는" in n and "건을 받아" in n for n in r["notes"])


async def test_region_is_judged_from_lead_not_whole_body(monkeypatch):
    patch_molit(monkeypatch, lists={})
    _no_web(monkeypatch)
    far = "가" * 700 + " 서울에서 열린 행사에서 소개됐다."
    _patch_news(monkeypatch, [_article("1", "주택 공급 정책 소개", far, subtitles=())])
    r = await external_tools.search_policy("주택 공급 정책", around_date="2026-12-01", complex_address=ADDR)
    item = r["items"][0]
    assert item["region_match"] == "unknown" and item["target_region"] is None  # 본문 뒤쪽의 '서울'은 근거로 쓰지 않는다
    assert item["summary_basis"] == "official_article_body_excerpt"


async def test_organization_filter_uses_minister_or_body(monkeypatch):
    patch_molit(monkeypatch, lists={})
    _no_web(monkeypatch)
    _patch_news(monkeypatch, [
        _article("1", "주택담보대출 규제 강화", "대출 규제", minister="금융위원회"),
        _article("2", "주택담보대출 규제 점검", "국토교통부 점검 결과", minister="국토교통부"),
        _article("3", "주택담보대출 규제 안내", "금융위원회는 규제를 안내했다", minister=None),  # 부처 미표기 -> 본문 앞부분으로 판단
    ])
    r = await external_tools.search_policy("주택담보대출 규제", around_date="2026-12-01", organization="금융위원회", complex_address=ADDR)
    assert sorted(i["title"] for i in r["items"]) == ["주택담보대출 규제 강화", "주택담보대출 규제 안내"]
    assert any(i["organization"] == "정책브리핑(부처 미표기)" for i in r["items"])


async def test_short_explicit_period_is_scanned_long_period_is_not(monkeypatch):
    patch_molit(monkeypatch, lists={})
    web = _no_web(monkeypatch)
    seen = _patch_news(monkeypatch, [])
    await external_tools.search_policy("주택 공급", "2026-11-20", "2026-12-10", complex_address=ADDR)
    assert seen["ranges"] == [(date(2026, 11, 20), date(2026, 12, 10))]

    seen["ranges"].clear()
    r = await external_tools.search_policy("주택 공급", "2026-01", "2026-12", complex_address=ADDR)
    assert seen["ranges"] == []  # 어느 30일을 볼지 추측하지 않는다
    assert any("around_date" in n for n in r["notes"])
    assert web["web"] == 1  # 정책뉴스를 못 쓰고 국토부 결과도 부족하면 마지막 보조로 웹 검색


async def test_scan_range_is_clipped_to_today(monkeypatch):
    patch_molit(monkeypatch, lists={})
    _no_web(monkeypatch)
    seen = _patch_news(monkeypatch, [])
    today = date.today()
    await external_tools.search_policy("주택 공급", around_date=today.isoformat(), complex_address=ADDR)
    assert seen["ranges"][0][1] == today


async def test_news_failure_is_reported_and_falls_back(monkeypatch):
    patch_molit(monkeypatch, lists={})
    web = _no_web(monkeypatch)
    _patch_news(monkeypatch, error="http_error")
    r = await external_tools.search_policy("주택 공급", around_date="2026-12-01", complex_address=ADDR)
    assert any("정책뉴스 조회 실패" in n for n in r["notes"])
    assert web["web"] == 1 and r["status"] == "no_data"


async def test_partial_window_failure_is_disclosed(monkeypatch):
    patch_molit(monkeypatch, lists={})
    _no_web(monkeypatch)
    _patch_news(monkeypatch, [_article("1", "주택 공급 정책 발표", "공급")], failed=["2026-11-20~2026-11-22"])
    r = await external_tools.search_policy("주택 공급 정책", around_date="2026-12-01", complex_address=ADDR)
    assert len(r["items"]) == 1 and any("2026-11-20~2026-11-22" in n for n in r["notes"])


async def test_sources_are_interleaved_and_deduped(monkeypatch):
    patch_molit(
        monkeypatch,
        lists={"주택 공급 정책": [molit_row("1", "주택 공급 정책 A", "2026-12-09"), molit_row("2", "주택 공급 정책 B", "2026-12-08")]},
        details={"1": molit_detail("국토부 A"), "2": molit_detail("국토부 B")},
    )
    _no_web(monkeypatch)
    _patch_news(monkeypatch, [_article("9", "주택 공급 정책 C", "공급", approved=date(2026, 12, 10)),
                              _article("8", "주택 공급 정책 A", "중복", approved=date(2026, 12, 10))])
    r = await external_tools.search_policy("주택 공급 정책", around_date="2026-12-05", max_results=3, complex_address=ADDR)
    kinds = [i["source_kind"] for i in r["items"]]
    assert len(r["items"]) == 3 and set(kinds) == {"molit_press_release", "policy_briefing_news"}  # 한 소스가 독점하지 않음
    assert sum(1 for i in r["items"] if i["title"] == "주택 공급 정책 A") == 1


async def test_around_date_validation():
    with pytest.raises(ToolArgumentError):
        await external_tools.search_policy("주택 공급", around_date="2026-13-40")
