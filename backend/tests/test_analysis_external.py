"""외부 조사 Tool 3개 + 그 아래 서비스 계층 테스트. 실제 네트워크 호출은 하지 않는다(전부 mock)."""

import httpx
import pytest

from app.analysis import external_tools
from app.analysis.internal_data import ToolArgumentError
from app.config import settings
from app.services import ecos_service, naver_search_service
from tests.analysis_helpers import molit_detail, molit_row, patch_molit


_REAL_CLIENT = httpx.AsyncClient  # monkeypatch로 덮어쓰기 전의 원본을 모듈 로드 시점에 잡아 둔다


def _patch_http(monkeypatch, handler):
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: _REAL_CLIENT(transport=httpx.MockTransport(handler), **kw))


def _news(title, link, pub, desc="송파구 아파트 매매가 상승"):
    return {"title": title, "originallink": link, "link": link, "description": desc, "pubDate": pub}


PUB_2025 = "Mon, 10 Mar 2025 09:00:00 +0900"
PUB_2023 = "Tue, 10 Jan 2023 09:00:00 +0900"


def _stub_news(monkeypatch, items, *, ok=True, error="http_error"):
    calls = []

    async def fake(query, display=100, start=1, sort="sim"):
        calls.append((query, start))
        return {"ok": True, "items": items} if ok else {"ok": False, "error": error, "status_code": 500}

    monkeypatch.setattr(external_tools.naver_search_service, "search_news", fake)
    return calls


# --- search_news -----------------------------------------------------------


async def test_search_news_cleans_filters_and_dedupes(monkeypatch):
    items = [
        _news("<b>송파구</b> 아파트 매매가 &quot;급등&quot;", "https://a.com/1", PUB_2025),
        _news("송파구 아파트 매매가 급등", "https://b.com/2", PUB_2025),  # 제목 중복
        _news("송파구 아파트 매매가 상승", "https://a.com/1", PUB_2025),  # URL 중복
        _news("송파구 아파트 매매가 하락 우려", "https://c.com/3", PUB_2023),  # 기간 밖
        _news("연예 뉴스", "https://d.com/4", PUB_2025, desc="무관한 내용"),  # 관련성 낮음
    ]
    _stub_news(monkeypatch, items)
    r = await external_tools.search_news("송파구 아파트 매매가", "2025-01", "2025-12")
    assert r["status"] == "ok"
    assert len(r["items"]) == 1
    item = r["items"][0]
    assert item["title"] == '송파구 아파트 매매가 "급등"'
    assert item["published_date"] == "2025-03-10" and item["url"] == "https://a.com/1"
    assert any("원인이라는 증거가 아닙니다" in n for n in r["notes"])


async def test_search_news_no_results_is_reported(monkeypatch):
    _stub_news(monkeypatch, [])
    r = await external_tools.search_news("존재하지않는검색어", "2025", "2025")
    assert r["status"] == "no_data" and r["items"] == []
    assert any("찾지 못했습니다" in n for n in r["notes"])


async def test_search_news_few_results_noted(monkeypatch):
    _stub_news(monkeypatch, [_news("송파구 아파트 매매가", "https://a.com/1", PUB_2025)])
    r = await external_tools.search_news("송파구 아파트 매매가")
    assert any("부족" in n for n in r["notes"])


async def test_search_news_api_failure_returns_error_status(monkeypatch):
    _stub_news(monkeypatch, [], ok=False)
    r = await external_tools.search_news("송파구 아파트")
    assert r["status"] == "error" and r["items"] == []


async def test_search_news_not_configured(monkeypatch):
    monkeypatch.setattr(settings, "NAVER_CLIENT_ID", "")
    r = await external_tools.search_news("송파구 아파트")
    assert r["status"] == "error" and r["error_type"] == "not_configured"


@pytest.mark.parametrize("kwargs", [{"query": "a"}, {"query": "x" * 101}, {"query": "송파구", "date_from": "2025-13"},
                                     {"query": "송파구", "date_from": "2025-06", "date_to": "2025-01"}])
async def test_search_news_rejects_bad_args(kwargs):
    with pytest.raises(ToolArgumentError):
        await external_tools.search_news(**kwargs)


async def test_search_news_caps_page_calls(monkeypatch):
    calls = _stub_news(monkeypatch, [_news(f"송파구 아파트 기사 {i}", f"https://a.com/{i}", PUB_2025) for i in range(100)])
    r = await external_tools.search_news("송파구 아파트", max_results=50)
    assert len(calls) <= external_tools.NEWS_PAGES
    assert len(r["items"]) <= external_tools.MAX_RESULTS_CAP


# --- search_policy ---------------------------------------------------------

ADDR = "서울특별시 강동구 암사동 509"


def _stub_web(monkeypatch, web=(), news=(), ok=True):
    calls = {"web": 0, "news": 0}

    async def fake_web(query, display=100, start=1):
        calls["web"] += 1
        return {"ok": True, "items": list(web)} if ok else {"ok": False, "error": "connection_error"}

    async def fake_news(query, display=100, start=1, sort="sim"):
        calls["news"] += 1
        return {"ok": True, "items": list(news)} if ok else {"ok": False, "error": "connection_error"}

    monkeypatch.setattr(external_tools.naver_search_service, "search_web", fake_web)
    monkeypatch.setattr(external_tools.naver_search_service, "search_news", fake_news)
    return calls


async def test_policy_molit_fields_dates_and_region(monkeypatch):
    state = patch_molit(
        monkeypatch,
        lists={"공공주택 복합지구": [molit_row("1", "서울 3곳 공공주택 복합지구 지정", "2025-10-30"), molit_row("2", "광주 공공주택 복합지구 협약", "2025-10-20")]},
        details={
            "1": molit_detail("상봉역 등 3곳 2,148호 복합지구 지정", "2026.1.1. 시행 예정", dept="도심주택공급총괄과"),
            "2": molit_detail("광주시-LH 협약 체결"),
        },
    )
    _stub_web(monkeypatch)
    r = await external_tools.search_policy("공공주택 복합지구", "2025-10", "2025-10", complex_address=ADDR)
    assert r["status"] == "ok" and r["source_type"] == "official"
    first = next(i for i in r["items"] if i["title"].startswith("서울"))
    assert first["organization"] == "국토교통부" and first["department"] == "도심주택공급총괄과"
    assert first["announced_at"] == "2025-10-30"  # 발표(게시)일
    assert first["effective_at"] == "2026-01-01" and first["implementation_status"] in ("scheduled", "effective_date_passed")
    assert first["policy_type"] == "주택토지"
    assert first["target_region"] == ["서울"] and first["region_match"] == "matched"
    assert first["summary"] == "상봉역 등 3곳 2,148호 복합지구 지정 / 2026.1.1. 시행 예정"  # 페이지 원문 그대로
    assert first["summary_basis"] == "official_page_summary" and first["content_fetched"] is True
    assert first["source_url"] == "https://www.molit.go.kr/USR/NEWS/m_71/dtl.jsp?id=1"
    other = next(i for i in r["items"] if i["title"].startswith("광주"))
    assert other["effective_at"] is None and other["implementation_status"] == "unconfirmed"  # 시행일은 추정하지 않는다
    assert other["target_region"] == ["광주"] and other["region_match"] == "not_matched"
    assert state["list_calls"][0]["section"] == "주택토지" and state["list_calls"][0]["start"] == "2025-10-01"


async def test_policy_unknown_region_and_effective_date_are_null_not_guessed(monkeypatch):
    patch_molit(monkeypatch, lists={"주택 공급": [molit_row("1", "주택 공급 확대 방안")]}, details={"1": molit_detail("공급 확대")})
    _stub_web(monkeypatch)
    r = await external_tools.search_policy("주택 공급", "2025", "2025", complex_address=ADDR)
    item = r["items"][0]
    assert item["target_region"] is None and item["region_match"] == "unknown"
    assert item["effective_at"] is None


async def test_policy_detail_failure_does_not_invent_summary(monkeypatch):
    patch_molit(monkeypatch, lists={"주택 공급": [molit_row("1", "주택 공급 확대 방안")]}, details={"1": None})
    _stub_web(monkeypatch)
    r = await external_tools.search_policy("주택 공급", "2025", "2025", complex_address=ADDR)
    item = r["items"][0]
    assert item["summary"] is None and item["summary_basis"] is None and item["content_fetched"] is False
    assert item["title"] == "주택 공급 확대 방안" and item["source_url"]


async def test_policy_irrelevant_results_are_dropped(monkeypatch):
    patch_molit(
        monkeypatch,
        lists={"공공주택 복합지구": [molit_row("1", "’25년 11월 주택통계"), molit_row("2", "공공주택 복합지구 지정")]},
        details={"1": molit_detail("통계 공표"), "2": molit_detail("복합지구 지정")},
    )
    _stub_web(monkeypatch)
    r = await external_tools.search_policy("공공주택 복합지구", "2025", "2025", complex_address=ADDR)
    assert [i["title"] for i in r["items"]] == ["공공주택 복합지구 지정"]


async def test_policy_falls_back_to_individual_keywords(monkeypatch):
    state = patch_molit(
        monkeypatch,
        lists={"전세 사기 예방 대책": [], "전세": [molit_row("1", "전세사기 예방 대책 발표")], "사기": [molit_row("1", "전세사기 예방 대책 발표")]},
        details={"1": molit_detail("전세사기 예방")},
    )
    _stub_web(monkeypatch)
    r = await external_tools.search_policy("전세 사기 예방 대책", "2025", "2025", complex_address=ADDR)
    assert len(r["items"]) == 1  # 같은 보도자료가 두 번 잡혀도 한 번만
    assert [c["keyword"] for c in state["list_calls"]][0] == "전세 사기 예방 대책" and len(state["list_calls"]) >= 2


async def test_policy_dedupes_across_sources(monkeypatch):
    patch_molit(monkeypatch, lists={"주택 공급": [molit_row("1", "주택 공급 확대 방안")]}, details={"1": molit_detail("공급 확대")})
    web = [{"title": "주택 공급 확대 방안", "link": "https://www.molit.go.kr/other", "description": "주택 공급 확대"}]
    _stub_web(monkeypatch, web=web)
    r = await external_tools.search_policy("주택 공급", "2025", "2025", complex_address=ADDR)
    assert len(r["items"]) == 1 and r["items"][0]["source_kind"] == "molit_press_release"


async def test_policy_other_agency_uses_official_web_only_and_marks_unverified(monkeypatch):
    state = patch_molit(monkeypatch)
    web = [
        {"title": "주택담보대출 리스크 관리기준", "link": "https://www.fsc.go.kr/a", "description": "주택담보대출 규제지역 수도권 LTV"},
        {"title": "주택담보대출 후기", "link": "https://blog.naver.com/x", "description": "주택담보대출 규제"},
        {"title": "주택담보대출 국토부 자료", "link": "https://www.molit.go.kr/b", "description": "주택담보대출 규제"},
    ]
    _stub_web(monkeypatch, web=web)
    r = await external_tools.search_policy("주택담보대출 규제", "2025", "2025", organization="금융위원회", complex_address=ADDR)
    assert state["sessions"] == 0  # 국토부 게시판은 조회하지 않음
    assert [i["organization"] for i in r["items"]] == ["금융위원회"]  # 블로그/타 기관 제외
    item = r["items"][0]
    assert item["summary_basis"] == "search_snippet_unverified" and item["content_fetched"] is False
    assert item["announced_at"] is None and item["source_kind"] == "official_web_search"
    assert item["region_match"] == "matched"  # 수도권 + 서울 단지


async def test_policy_partial_failure_still_returns_other_source(monkeypatch):
    patch_molit(monkeypatch, list_error="connection_error")
    web = [{"title": "주택 공급 방안", "link": "https://www.korea.kr/a", "description": "주택 공급 방안"}]
    _stub_web(monkeypatch, web=web)
    r = await external_tools.search_policy("주택 공급", "2025", "2025", complex_address=ADDR)
    assert r["status"] == "ok" and r["items"][0]["organization"] == "정책브리핑(정부 공식)"
    assert any("국토교통부 보도자료 조회 실패" in n for n in r["notes"])


async def test_policy_all_sources_fail_is_error(monkeypatch):
    patch_molit(monkeypatch, list_error="parse_error")
    _stub_web(monkeypatch, ok=False)
    r = await external_tools.search_policy("주택 공급", "2025", "2025", complex_address=ADDR)
    assert r["status"] == "error" and r["items"] == []


async def test_policy_no_result_is_marked_unconfirmed(monkeypatch):
    patch_molit(monkeypatch, lists={})
    _stub_web(monkeypatch)
    r = await external_tools.search_policy("존재하지않는정책", "2025", "2025", complex_address=ADDR)
    assert r["status"] == "no_data"
    assert any("확인되지 않은" in n for n in r["notes"])


async def test_policy_default_period_is_disclosed(monkeypatch):
    state = patch_molit(monkeypatch, lists={})
    _stub_web(monkeypatch)
    r = await external_tools.search_policy("주택 공급", complex_address=ADDR)
    assert any("기간이 지정되지 않아" in n for n in r["notes"])
    assert state["list_calls"][0]["start"] and state["list_calls"][0]["end"]


@pytest.mark.parametrize(
    "kwargs",
    [{"query": "a"}, {"query": "주택 공급", "policy_field": "없는분야"}, {"query": "주택 공급", "date_from": "2025-06", "date_to": "2025-01"}],
)
async def test_policy_rejects_bad_args(kwargs):
    with pytest.raises(ToolArgumentError):
        await external_tools.search_policy(**kwargs)


# --- get_economic_data -----------------------------------------------------


def _stub_ecos(monkeypatch, rows=None, error=None):
    seen = {}

    async def fake(stat_code, cycle, start, end, item_code):
        seen.update(stat_code=stat_code, cycle=cycle, start=start, end=end, item_code=item_code)
        if error:
            return {"ok": False, "error": error}
        return {"ok": True, "rows": rows or []}

    monkeypatch.setattr(external_tools.ecos_service, "get_statistic", fake)
    return seen


def _rows(pairs):
    return [{"TIME": t, "DATA_VALUE": str(v)} for t, v in pairs]


async def test_economic_data_summary_changes_and_previous_period(monkeypatch):
    rows = _rows([("202401", 3.50), ("202406", 3.50), ("202412", 3.00), ("202501", 3.00), ("202502", 2.75), ("202505", 2.50)])
    seen = _stub_ecos(monkeypatch, rows)
    r = await external_tools.get_economic_data("base_rate", "2025-01", "2025-06")
    assert seen["stat_code"] == "722Y001" and seen["start"] == "202407"  # 직전 6개월부터 한 번에 조회
    assert r["status"] == "ok"
    assert r["summary"]["start_value"] == 3.00 and r["summary"]["end_value"] == 2.50
    assert r["summary"]["change_pt"] == -0.5
    assert [c["month"] for c in r["changes"]] == ["2025-02", "2025-05"]
    assert r["previous_period"]["end_value"] == 3.00
    assert any("2025-05까지만" in n for n in r["notes"])  # 마지막 달 데이터가 없음을 표시


async def test_economic_data_rejects_unsupported_indicator():
    with pytest.raises(ToolArgumentError):
        await external_tools.get_economic_data("cpi'; DROP", "2025", "2025")


async def test_economic_data_no_data(monkeypatch):
    _stub_ecos(monkeypatch, [])
    r = await external_tools.get_economic_data("mortgage_rate", "2025", "2025")
    assert r["status"] == "no_data"


async def test_economic_data_api_error(monkeypatch):
    _stub_ecos(monkeypatch, error="api_error")
    r = await external_tools.get_economic_data("base_rate", "2025", "2025")
    assert r["status"] == "error" and r["indicator"] == "base_rate"


async def test_economic_data_not_configured(monkeypatch):
    monkeypatch.setattr(settings, "ECOS_API_KEY", "")
    r = await external_tools.get_economic_data("base_rate", "2025", "2025")
    assert r["status"] == "error" and r["error_type"] == "not_configured"


# --- 서비스 계층 (HTTP mock) ------------------------------------------------


async def test_naver_service_sends_credentials_and_parses(monkeypatch):
    monkeypatch.setattr(settings, "NAVER_CLIENT_ID", "cid")
    monkeypatch.setattr(settings, "NAVER_CLIENT_SECRET", "csecret")
    captured = {}

    def handler(request):
        captured["headers"] = request.headers
        captured["url"] = str(request.url)
        return httpx.Response(200, json={"total": 1, "items": [{"title": "t"}]})

    _patch_http(monkeypatch, handler)
    r = await naver_search_service.search_news("송파구")
    assert r["ok"] and r["items"] == [{"title": "t"}]
    assert captured["headers"]["x-ncp-apigw-api-key-id"] == "cid"
    assert captured["headers"]["x-ncp-apigw-api-key"] == "csecret"
    assert "x-naver-client-id" not in captured["headers"]  # 이관 전 방식의 헤더는 쓰지 않는다
    assert captured["url"].startswith("https://naverapihub.apigw.ntruss.com/search/v1/news?")
    assert "query=" in captured["url"] and "sort=date" in captured["url"] and "display=100" in captured["url"]


async def test_naver_service_http_error_and_timeout(monkeypatch):
    monkeypatch.setattr(settings, "NAVER_CLIENT_ID", "cid")
    monkeypatch.setattr(settings, "NAVER_CLIENT_SECRET", "csecret")
    _patch_http(monkeypatch, lambda req: httpx.Response(401, text="unauthorized"))
    r = await naver_search_service.search_news("x")
    assert not r["ok"] and r["error"] == "http_error" and r["status_code"] == 401

    def boom(req):
        raise httpx.ConnectTimeout("timeout")

    _patch_http(monkeypatch, boom)
    r = await naver_search_service.search_web("x")
    assert not r["ok"] and r["error"] == "connection_error"


async def test_ecos_service_variants_and_key_not_leaked(monkeypatch, caplog):
    monkeypatch.setattr(settings, "ECOS_API_KEY", "SECRETKEY123")
    _patch_http(monkeypatch, lambda req: httpx.Response(200, json={"StatisticSearch": {"row": [{"TIME": "202501", "DATA_VALUE": "3"}]}}))
    assert (await ecos_service.get_statistic("722Y001", "M", "202501", "202501", "0101000"))["rows"]

    _patch_http(monkeypatch, lambda req: httpx.Response(200, json={"RESULT": {"CODE": "INFO-200", "MESSAGE": "없음"}}))
    assert (await ecos_service.get_statistic("722Y001", "M", "202501", "202501", "0101000")) == {"ok": True, "rows": []}

    _patch_http(monkeypatch, lambda req: httpx.Response(200, json={"RESULT": {"CODE": "ERROR-100", "MESSAGE": "인증키 오류"}}))
    r = await ecos_service.get_statistic("722Y001", "M", "202501", "202501", "0101000")
    assert not r["ok"] and r["error"] == "api_error"

    def boom(req):
        raise httpx.ConnectError("connect failed for https://ecos.bok.or.kr/api/StatisticSearch/SECRETKEY123/json")

    _patch_http(monkeypatch, boom)
    caplog.set_level("DEBUG")
    r = await ecos_service.get_statistic("722Y001", "M", "202501", "202501", "0101000")
    assert r["error"] == "connection_error"
    assert "SECRETKEY123" not in str(r) and "SECRETKEY123" not in caplog.text
