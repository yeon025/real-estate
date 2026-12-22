"""POST /api/analysis HTTP 레이어 테스트 (가짜 LLM을 의존성 오버라이드로 주입)."""

import pytest

from app.analysis import external_tools
from app.analysis.agent import Claim
from app.config import settings
from app.main import app
from app.routers.analysis import get_llm
from tests.analysis_helpers import FakeLLM, add_sale, call, final_answer
from tests.conftest import auth_headers, make_complex, make_user

URL = "/api/analysis"


@pytest.fixture
def use_llm():
    def _set(llm):
        app.dependency_overrides[get_llm] = lambda: llm

    yield _set
    app.dependency_overrides.pop(get_llm, None)


async def _setup(db):
    c = await make_complex(db, kapt_code="API_T1", name="API테스트단지", sigungu_code="11680")
    u = await make_user(db, email="analysis-api@example.com")
    for i in range(3):
        await add_sale(db, "API_T1", 2025, 3, i + 1, 100000 + i * 1000, floor=i + 1)
    return c, u


async def test_guest_without_token_is_allowed(client, db_session, use_llm):
    """로그인 없이(게스트) 호출해도 레이트리밋에 걸리기 전까지는 정상 동작한다."""
    await _setup(db_session)
    use_llm(FakeLLM([]))
    res = await client.post(URL, json={"complexId": "API_T1", "question": "가격이 왜 올랐어?"})
    assert res.status_code == 200


async def test_guest_short_window_rate_limited(client, db_session, use_llm, monkeypatch):
    await _setup(db_session)
    monkeypatch.setattr(settings, "GUEST_ANALYSIS_LIMIT_SHORT", 2)
    monkeypatch.setattr(settings, "GUEST_ANALYSIS_LIMIT_DAILY", 100)
    use_llm(FakeLLM([]))
    body = {"complexId": "API_T1", "question": "가격이 왜 올랐어?"}
    assert (await client.post(URL, json=body)).status_code == 200
    assert (await client.post(URL, json=body)).status_code == 200
    res = await client.post(URL, json=body)
    assert res.status_code == 429
    assert res.json()["detail"]["code"] == "GUEST_RATE_LIMITED"


async def test_guest_daily_limit_blocks_even_outside_short_window(client, db_session, use_llm, monkeypatch):
    await _setup(db_session)
    monkeypatch.setattr(settings, "GUEST_ANALYSIS_LIMIT_SHORT", 100)
    monkeypatch.setattr(settings, "GUEST_ANALYSIS_LIMIT_DAILY", 2)
    use_llm(FakeLLM([]))
    body = {"complexId": "API_T1", "question": "가격이 왜 올랐어?"}
    assert (await client.post(URL, json=body)).status_code == 200
    assert (await client.post(URL, json=body)).status_code == 200
    res = await client.post(URL, json=body)
    assert res.status_code == 429
    assert res.json()["detail"]["code"] == "GUEST_RATE_LIMITED"


async def test_logged_in_user_is_not_rate_limited(client, db_session, use_llm, monkeypatch):
    _, u = await _setup(db_session)
    monkeypatch.setattr(settings, "GUEST_ANALYSIS_LIMIT_SHORT", 1)
    monkeypatch.setattr(settings, "GUEST_ANALYSIS_LIMIT_DAILY", 1)
    use_llm(FakeLLM([]))
    body = {"complexId": "API_T1", "question": "가격이 왜 올랐어?"}
    for _ in range(3):
        res = await client.post(URL, json=body, headers=auth_headers(u))
        assert res.status_code == 200


async def test_unknown_complex(client, db_session, use_llm):
    _, u = await _setup(db_session)
    use_llm(FakeLLM([]))
    res = await client.post(URL, json={"complexId": "NOPE", "question": "가격이 왜 올랐어?"}, headers=auth_headers(u))
    assert res.status_code == 404 and res.json()["detail"]["code"] == "COMPLEX_NOT_FOUND"


@pytest.mark.parametrize(
    "body",
    [
        {"complexId": "API_T1", "question": ""},
        {"complexId": "API_T1", "question": " a "},
        {"complexId": "API_T1", "question": "가" * 501},
        {"complexId": "", "question": "가격이 왜 올랐어?"},
        {"complexId": "X" * 33, "question": "가격이 왜 올랐어?"},
        {"question": "가격이 왜 올랐어?"},
        {"complexId": "API_T1"},
    ],
)
async def test_invalid_request_body(client, db_session, use_llm, body):
    _, u = await _setup(db_session)
    use_llm(FakeLLM([]))
    res = await client.post(URL, json=body, headers=auth_headers(u))
    assert res.status_code == 422


async def test_llm_not_configured_returns_503(client, db_session, monkeypatch):
    _, u = await _setup(db_session)
    monkeypatch.setattr(settings, "LLM_PROVIDER", "")
    res = await client.post(URL, json={"complexId": "API_T1", "question": "가격이 왜 올랐어?"}, headers=auth_headers(u))
    assert res.status_code == 503 and res.json()["detail"]["code"] == "LLM_NOT_CONFIGURED"


async def test_successful_analysis(client, db_session, use_llm, monkeypatch):
    _, u = await _setup(db_session)

    async def news(query, display=100, start=1, sort="sim"):
        return {"ok": True, "items": [{"title": "API테스트단지 매매가 상승", "originallink": "https://news.example.com/1", "link": "x",
                                       "description": "API테스트단지 매매가 상승", "pubDate": "Mon, 10 Mar 2025 09:00:00 +0900"}]}

    monkeypatch.setattr(external_tools.naver_search_service, "search_news", news)
    use_llm(FakeLLM(
        [[call("get_sale_data", {"date_from": "2025", "date_to": "2025"}, "c1"),
          call("search_news", {"query": "API테스트단지 매매가"}, "c2")]],
        final=final_answer(
            summary="2025년 3월 거래가 있었습니다.",
            confirmed_facts=[Claim(text="2025년 3월 매매 3건", source_ids=["D1"])],
            possible_causes=[Claim(text="상승 보도가 같은 시기에 있었으나 인과는 확인되지 않음", source_ids=["N1"])],
            unverified=["정책 영향은 조사하지 않음"],
        ),
    ))
    res = await client.post(URL, json={"complexId": "API_T1", "question": "2025년 매매가격이 오른 이유가 뭐야?"}, headers=auth_headers(u))
    assert res.status_code == 200
    body = res.json()
    assert body["question"] == "2025년 매매가격이 오른 이유가 뭐야?"
    assert body["complexId"] == "API_T1" and body["complexName"] == "API테스트단지"
    assert body["summary"] and body["detail"]
    assert body["confirmedFacts"] == [{"text": "2025년 3월 매매 3건", "sourceIds": ["D1"]}]
    assert body["possibleCauses"][0]["sourceIds"] == ["N1"]
    assert body["unverified"] == ["정책 영향은 조사하지 않음"]
    assert body["clarificationQuestion"] is None
    sources = {s["id"]: s for s in body["sources"]}
    assert sources["N1"]["url"] == "https://news.example.com/1" and sources["N1"]["date"] == "2025-03-10"
    assert [t["name"] for t in body["toolsUsed"]] == ["get_sale_data", "search_news"]
    assert all(t["status"] == "ok" for t in body["toolsUsed"])
    assert body["meta"]["llmCalls"] >= 2 and body["meta"]["toolCalls"] == 2


async def test_llm_error_maps_to_502(client, db_session, use_llm):
    _, u = await _setup(db_session)
    use_llm(FakeLLM([], fail_with=ConnectionError("down")))
    res = await client.post(URL, json={"complexId": "API_T1", "question": "가격이 왜 올랐어?"}, headers=auth_headers(u))
    assert res.status_code == 502 and res.json()["detail"]["code"] == "LLM_ERROR"


async def test_all_core_data_failing_maps_to_502(client, db_session, use_llm, monkeypatch):
    _, u = await _setup(db_session)

    async def ecos_fail(*a, **k):
        return {"ok": False, "error": "connection_error"}

    monkeypatch.setattr(external_tools.ecos_service, "get_statistic", ecos_fail)
    use_llm(FakeLLM([[call("get_economic_data", {"indicator": "base_rate", "date_from": "2025", "date_to": "2025"})]]))
    res = await client.post(URL, json={"complexId": "API_T1", "question": "금리 알려줘"}, headers=auth_headers(u))
    assert res.status_code == 502 and res.json()["detail"]["code"] == "ANALYSIS_DATA_UNAVAILABLE"


async def test_partial_failure_still_returns_200_with_warning(client, db_session, use_llm, monkeypatch):
    _, u = await _setup(db_session)

    async def ecos_boom(*a, **k):
        raise RuntimeError("x")

    monkeypatch.setattr(external_tools.ecos_service, "get_statistic", ecos_boom)
    use_llm(FakeLLM([[call("get_sale_data", {"date_from": "2025", "date_to": "2025"}, "c1"),
                      call("get_economic_data", {"indicator": "base_rate", "date_from": "2025", "date_to": "2025"}, "c2")]]))
    res = await client.post(URL, json={"complexId": "API_T1", "question": "가격과 금리 알려줘"}, headers=auth_headers(u))
    assert res.status_code == 200
    assert [t["status"] for t in res.json()["toolsUsed"]] == ["ok", "error"]
    assert res.json()["meta"]["warnings"]


async def test_clarification_response(client, db_session, use_llm):
    _, u = await _setup(db_session)
    use_llm(FakeLLM([], final=final_answer(clarification_question="어느 기간을 보시겠어요?")))
    res = await client.post(URL, json={"complexId": "API_T1", "question": "가격 알려줘"}, headers=auth_headers(u))
    assert res.status_code == 200 and res.json()["clarificationQuestion"] == "어느 기간을 보시겠어요?"
    assert res.json()["toolsUsed"] == []
