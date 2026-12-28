"""Agent 오케스트레이터 테스트. LLM은 스크립트된 가짜, 외부 API는 mock, 내부 DB는 실제 DB(롤백)를 쓴다."""

import asyncio

import pytest

from app.analysis import external_tools, tools as tool_defs
from app.analysis.agent import AgentTimeout, AnalysisAgent, AnalysisDataUnavailable, Claim, LLMCallError
from app.analysis.internal_data import AnalysisContext
from app.config import settings
from tests.analysis_helpers import FakeLLM, add_sale, call, final_answer, molit_detail, molit_row, patch_molit
from tests.conftest import make_complex, make_user

PUB = "Mon, 10 Mar 2025 09:00:00 +0900"


@pytest.fixture
async def ctx(db_session):
    c = await make_complex(db_session, kapt_code="AG_T1", name="에이전트테스트", sigungu_code="11680")
    u = await make_user(db_session, email="agent@example.com")
    for i in range(3):
        await add_sale(db_session, "AG_T1", 2025, 3, i + 1, 100000 + i * 1000, floor=i + 1)
    return AnalysisContext(db=db_session, complex=c, user_id=u.id)


@pytest.fixture
def stub_external(monkeypatch):
    calls = {"news": [], "policy_web": 0, "ecos": 0}

    async def news(query, display=100, start=1, sort="sim"):
        calls["news"].append(query)
        return {"ok": True, "items": [{"title": "에이전트 단지 매매가 상승", "originallink": f"https://a.com/{len(calls['news'])}{start}",
                                       "link": "x", "description": "에이전트 단지 매매가 상승 소식", "pubDate": PUB}]}

    async def web(query, display=100, start=1):
        calls["policy_web"] += 1
        return {"ok": True, "items": [{"title": "주택 정책 발표", "link": "https://www.molit.go.kr/p", "description": "주택 정책 발표"}]}

    async def ecos(stat_code, cycle, start, end, item_code):
        calls["ecos"] += 1
        return {"ok": True, "rows": [{"TIME": "202501", "DATA_VALUE": "3.0"}, {"TIME": "202503", "DATA_VALUE": "2.75"}]}

    monkeypatch.setattr(external_tools.naver_search_service, "search_news", news)
    monkeypatch.setattr(external_tools.naver_search_service, "search_web", web)
    patch_molit(
        monkeypatch,
        lists={"*": [molit_row("1", "주택 정책 발표 A"), molit_row("2", "주택 정책 발표 B")]},
        details={"1": molit_detail("주택 정책 A 요약"), "2": molit_detail("주택 정책 B 요약")},
    )
    monkeypatch.setattr(external_tools.ecos_service, "get_statistic", ecos)
    return calls


def _agent(llm, ctx, **cfg):
    config = settings.model_copy(update=cfg) if cfg else settings
    return AnalysisAgent(llm, ctx, complex_id="AG_T1", config=config)


SALE = ("get_sale_data", {"date_from": "2025", "date_to": "2025"})


async def test_only_needed_tool_is_called(ctx, stub_external):
    llm = FakeLLM([[call("get_economic_data", {"indicator": "base_rate", "date_from": "2025-01", "date_to": "2025-03"})]])
    result = await _agent(llm, ctx).run("최근 기준금리가 어떻게 변했어?")
    assert [r.name for r in result.tool_runs] == ["get_economic_data"]
    assert stub_external["ecos"] == 1 and stub_external["news"] == [] and stub_external["policy_web"] == 0


async def test_multi_tool_first_round_does_not_count_as_followup(ctx, stub_external):
    llm = FakeLLM([[call(*SALE, "c1"), call("search_news", {"query": "에이전트 단지 매매가", "date_from": "2025", "date_to": "2025"}, "c2"),
                    call("search_policy", {"query": "주택 정책"}, "c3")]])
    result = await _agent(llm, ctx).run("2025년 매매가격 상승 이유?")
    assert [r.status for r in result.tool_runs] == ["ok", "ok", "ok"]
    assert result.followup_calls == 0


async def test_followup_call_after_first_results(ctx, stub_external):
    llm = FakeLLM([[call(*SALE, "c1")], [call("search_news", {"query": "에이전트 단지 2025년 3월", "date_from": "2025-03"}, "c2")]])
    result = await _agent(llm, ctx).run("2025년 매매가격이 오른 이유?")
    assert result.followup_calls == 1
    assert llm.tool_llm_calls == 3  # 1차 선택 + 후속 선택 + (Tool 없는) 종료 판단
    assert result.llm_calls == 4  # + 최종 답변


async def test_followup_calls_are_capped_at_three(ctx, stub_external):
    q = lambda i: call("search_news", {"query": f"에이전트 단지 검색어{i}"}, f"n{i}")
    llm = FakeLLM([[call(*SALE, "c1")], [q(1), q(2), q(3), q(4), q(5)], [q(6)]])
    result = await _agent(llm, ctx).run("질문입니다")
    statuses = [r.status for r in result.tool_runs]
    assert result.followup_calls == 3
    assert statuses.count("ok") + statuses.count("no_data") == 4  # 초기 1 + 추가 3
    assert statuses.count("skipped_limit") == 2
    assert len(stub_external["news"]) <= 3 * external_tools.NEWS_PAGES
    # 예산을 다 쓰면 더 이상 Tool을 고르게 하지 않고 바로 최종 답변으로 간다
    assert llm.tool_llm_calls == 2 and llm.final_calls == 1


async def test_duplicate_call_is_blocked_and_not_counted(ctx, stub_external):
    n1 = call("search_news", {"query": "에이전트 단지  매매가"}, "n1")
    n2 = call("search_news", {"query": "에이전트 단지 매매가"}, "n2")  # 공백/대소문자만 다른 같은 검색
    llm = FakeLLM([[call(*SALE, "c1")], [n1, n2]])
    result = await _agent(llm, ctx).run("질문입니다")
    assert [r.status for r in result.tool_runs][-1] == "skipped_duplicate"
    assert result.followup_calls == 1


async def test_invalid_args_are_reported_to_llm_and_not_counted(ctx, stub_external):
    llm = FakeLLM([[call("get_sale_data", {"date_from": "2025-13", "date_to": "2025"}, "c1"),
                    call("get_economic_data", {"indicator": "임의지표", "date_from": "2025", "date_to": "2025"}, "c2"),
                    call("drop_tables", {}, "c3")]])
    result = await _agent(llm, ctx).run("질문입니다")
    assert [r.status for r in result.tool_runs] == ["invalid_args"] * 3
    assert stub_external["ecos"] == 0  # LLM이 임의 지표 코드를 요청해도 ECOS를 호출하지 않는다
    assert result.followup_calls == 0


async def test_partial_tool_failure_continues_analysis(ctx, monkeypatch):
    async def news_fail(query, display=100, start=1, sort="sim"):
        return {"ok": False, "error": "connection_error"}

    monkeypatch.setattr(external_tools.naver_search_service, "search_news", news_fail)
    llm = FakeLLM([[call(*SALE, "c1"), call("search_news", {"query": "에이전트 단지"}, "c2")]],
                  final=final_answer(unverified=["뉴스 조회 실패"]))
    result = await _agent(llm, ctx).run("질문입니다")
    assert [r.status for r in result.tool_runs] == ["ok", "error"]
    assert result.answer.unverified == ["뉴스 조회 실패"]


async def test_tool_exception_is_isolated(ctx, monkeypatch):
    async def boom(*a, **k):
        raise RuntimeError("unexpected")

    monkeypatch.setattr(external_tools.ecos_service, "get_statistic", boom)
    llm = FakeLLM([[call(*SALE, "c1"), call("get_economic_data", {"indicator": "base_rate", "date_from": "2025", "date_to": "2025"}, "c2")]])
    result = await _agent(llm, ctx).run("질문입니다")
    assert [r.status for r in result.tool_runs] == ["ok", "error"]
    assert any("get_economic_data" in w for w in result.warnings)


async def test_all_tools_failing_raises(ctx, monkeypatch):
    async def ecos_fail(*a, **k):
        return {"ok": False, "error": "connection_error"}

    monkeypatch.setattr(external_tools.ecos_service, "get_statistic", ecos_fail)
    llm = FakeLLM([[call("get_economic_data", {"indicator": "base_rate", "date_from": "2025", "date_to": "2025"})]])
    with pytest.raises(AnalysisDataUnavailable):
        await _agent(llm, ctx).run("금리 알려줘")


async def test_tool_timeout_is_recorded(ctx, monkeypatch):
    async def slow(*a, **k):
        await asyncio.sleep(5)

    monkeypatch.setattr(external_tools.ecos_service, "get_statistic", slow)
    llm = FakeLLM([[call(*SALE, "c1"), call("get_economic_data", {"indicator": "base_rate", "date_from": "2025", "date_to": "2025"}, "c2")]])
    result = await _agent(llm, ctx, AGENT_TOOL_TIMEOUT_SEC=0.2).run("질문입니다")
    assert [r.status for r in result.tool_runs] == ["ok", "timeout"]


async def test_external_api_budget_enforced(ctx, stub_external):
    llm = FakeLLM([[call("search_news", {"query": "에이전트 단지"}, "c1"), call("search_policy", {"query": "주택 정책"}, "c2")]])
    result = await _agent(llm, ctx, AGENT_MAX_EXTERNAL_API_CALLS=tool_defs.EXTERNAL_API_COST["search_news"]).run("질문입니다")
    assert [r.status for r in result.tool_runs] == ["ok", "skipped_limit"]
    assert stub_external["policy_web"] == 0


async def test_initial_call_cap(ctx, stub_external):
    calls = [call("search_news", {"query": f"에이전트 단지 {i}"}, f"c{i}") for i in range(4)]
    result = await _agent(FakeLLM([calls]), ctx, AGENT_MAX_INITIAL_CALLS=2).run("질문입니다")
    assert [r.status for r in result.tool_runs].count("skipped_limit") == 2


async def test_llm_call_cap_prevents_endless_loop(ctx, stub_external):
    rounds = [[call("search_news", {"query": f"에이전트 단지 {i}"}, f"c{i}")] for i in range(50)]
    llm = FakeLLM(rounds)
    result = await _agent(llm, ctx, AGENT_MAX_LLM_CALLS=3, AGENT_MAX_FOLLOWUP_CALLS=99).run("질문입니다")
    assert result.llm_calls <= 3


async def test_total_time_limit_skips_tools_but_still_answers(ctx, stub_external):
    llm = FakeLLM([[call(*SALE)]])
    result = await _agent(llm, ctx, AGENT_TOTAL_TIMEOUT_SEC=1.0).run("질문입니다")  # 남은 시간 < 최종 답변 예약 시간
    assert result.tool_runs[0].status == "skipped_limit"
    assert llm.final_calls == 1


async def test_final_answer_keeps_valid_sources_and_demotes_invented_ones(ctx, stub_external):
    llm = FakeLLM(
        [[call(*SALE, "c1"), call("search_news", {"query": "에이전트 단지 매매가"}, "c2")]],
        final=final_answer(
            confirmed_facts=[Claim(text="2025년 3월 거래 3건", source_ids=["D1"]), Claim(text="근거 없는 주장", source_ids=["X99"])],
            possible_causes=[Claim(text="뉴스에 상승 보도가 있었음", source_ids=["N1"]), Claim(text="출처 없는 원인", source_ids=[])],
        ),
    )
    result = await _agent(llm, ctx).run("2025년 매매가격 상승 이유?")
    ans = result.answer
    assert [c.text for c in ans.confirmed_facts] == ["2025년 3월 거래 3건"]
    assert [c.text for c in ans.possible_causes] == ["뉴스에 상승 보도가 있었음"]
    assert sum("출처 미확인" in u for u in ans.unverified) == 2 and result.dropped_claims == 2
    by_id = {s["id"]: s for s in result.sources}
    assert set(by_id) == {"D1", "N1"}
    assert by_id["N1"]["url"].startswith("https://") and by_id["N1"]["date"] == "2025-03-10" and by_id["N1"]["title"]
    assert by_id["D1"]["type"] == "internal"


async def test_final_prompt_contains_tool_results_not_llm_memory(ctx, stub_external):
    llm = FakeLLM([[call(*SALE)]])
    await _agent(llm, ctx).run("2025년 매매가격?")
    text = llm.final_messages[-1].content
    assert "get_sale_data" in text and "102000" in text  # DB에서 읽은 실제 값이 최종 단계에 전달됨


async def test_clarification_question_passthrough(ctx):
    llm = FakeLLM([], final=final_answer(clarification_question="어느 기간을 보시겠어요?"))
    result = await _agent(llm, ctx).run("가격 알려줘")
    assert result.tool_runs == [] and result.answer.clarification_question == "어느 기간을 보시겠어요?"


async def test_llm_failure_is_distinguished(ctx):
    with pytest.raises(LLMCallError):
        await _agent(FakeLLM([], fail_with=ConnectionError("down")), ctx).run("질문입니다")


async def test_llm_timeout_maps_to_agent_timeout(ctx):
    class Slow(FakeLLM):
        def bind_tools(self, tools):
            class B:
                async def ainvoke(self, messages):
                    await asyncio.sleep(10)

            return B()

    # 총 제한이 5초 미만이어도 LLM 호출 하한(5초)이 있으므로 이 값으로 충분히 빨리 끝난다
    with pytest.raises(AgentTimeout):
        await _agent(Slow([]), ctx, AGENT_TOTAL_TIMEOUT_SEC=0.1).run("질문입니다")


class _ApiError(Exception):
    def __init__(self, code):
        super().__init__(f"{code} error")
        self.code = code


async def test_transient_llm_error_is_retried(ctx, stub_external, monkeypatch):
    monkeypatch.setattr("app.analysis.agent.LLM_RETRY_BASE_DELAY", 0.0)
    llm = FakeLLM([], fail_with=_ApiError(503))
    original = llm.bind_tools
    attempts = {"n": 0}

    def bind(tools):
        bound = original(tools)

        class Flaky:
            async def ainvoke(self, messages):
                attempts["n"] += 1
                if attempts["n"] <= 2:
                    raise _ApiError(503)
                llm.fail_with = None
                return await bound.ainvoke(messages)

        return Flaky()

    llm.bind_tools = bind
    result = await _agent(llm, ctx).run("이 단지에 대해 간단히 소개해줘")  # 핵심 자료(가격/금리) 보충 조회가 없는 질문
    assert attempts["n"] == 3
    assert result.llm_calls == 2  # 재시도는 LLM 호출 횟수에 포함하지 않는다(Tool 선택 1회 + 최종 답변 1회)


async def test_non_transient_llm_error_is_not_retried(ctx, stub_external, monkeypatch):
    monkeypatch.setattr("app.analysis.agent.LLM_RETRY_BASE_DELAY", 0.0)
    attempts = {"n": 0}
    llm = FakeLLM([])

    def bind(tools):
        class Bad:
            async def ainvoke(self, messages):
                attempts["n"] += 1
                raise _ApiError(400)

        return Bad()

    llm.bind_tools = bind
    with pytest.raises(LLMCallError):
        await _agent(llm, ctx).run("질문입니다")
    assert attempts["n"] == 1


# --- 수치 재작성: 확인되지 않은 금액(자릿수 실수)이 있으면 최종 답변을 한 번만 다시 쓴다 -------------------


def _ans(text: str):
    return final_answer(summary=text, detail="세부")


async def test_unverified_number_triggers_one_rewrite_with_hint(ctx, stub_external):
    # 거래가는 10억(100,000만원)대인데 LLM이 '1억 100만원'(10,100만원)으로 자릿수를 잘못 옮긴 경우
    llm = FakeLLM([[call(*SALE)]], finals=[_ans("평균 거래가는 1억 100만원입니다."), _ans("평균 거래가는 10억 1,000만원입니다.")])
    result = await _agent(llm, ctx).run("2025년 매매가는?")
    assert llm.final_calls == 2 and result.rewritten and result.rewrite_outcome == "adopted"
    assert result.answer.summary == "평균 거래가는 10억 1,000만원입니다."
    assert not any("수치(" in w for w in result.warnings)
    feedback = llm.all_final_messages[1][-1].content
    assert "수치 검증 피드백" in feedback and "1억 100만원" in feedback and "10억 1,000만원" in feedback  # 힌트가 자릿수 오류를 짚는다
    assert "수치 검증 피드백" not in llm.all_final_messages[0][-1].content


async def test_rewrite_that_does_not_reduce_bad_numbers_is_discarded(ctx, stub_external):
    llm = FakeLLM([[call(*SALE)]], finals=[_ans("평균 거래가는 1억 100만원입니다."), _ans("평균 거래가는 1억 200만원입니다.")])
    result = await _agent(llm, ctx).run("2025년 매매가는?")
    assert llm.final_calls == 2 and not result.rewritten and result.rewrite_outcome == "discarded"
    assert result.answer.summary == "평균 거래가는 1억 100만원입니다."  # 더 나아지지 않았으니 원래 답변 유지
    assert any("수치(" in w for w in result.warnings)  # 경고는 그대로 남는다


async def test_no_rewrite_when_all_numbers_verified(ctx, stub_external):
    llm = FakeLLM([[call(*SALE)]], final=_ans("평균 거래가는 10억 1,000만원입니다."))
    result = await _agent(llm, ctx).run("2025년 매매가는?")
    assert llm.final_calls == 1 and not result.rewritten and result.rewrite_outcome == "none"


async def test_rewrite_can_be_disabled(ctx, stub_external):
    llm = FakeLLM([[call(*SALE)]], final=_ans("평균 거래가는 1억 100만원입니다."))
    result = await _agent(llm, ctx, AGENT_NUMBER_REWRITE=False).run("2025년 매매가는?")
    assert llm.final_calls == 1 and not result.rewritten and any("수치(" in w for w in result.warnings)


async def test_rewrite_respects_llm_call_cap(ctx, stub_external):
    # 한도가 2회면 Tool 선택 1회 + 최종 답변 1회로 소진되어 재작성할 호출이 남지 않는다.
    llm = FakeLLM([[call(*SALE)]], final=_ans("평균 거래가는 1억 100만원입니다."))
    result = await _agent(llm, ctx, AGENT_MAX_LLM_CALLS=2).run("2025년 매매가는?")
    assert llm.final_calls == 1 and result.llm_calls == 2 and not result.rewritten


async def test_clarification_answer_is_never_rewritten(ctx):
    llm = FakeLLM([], final=final_answer(summary="평균 1억 100만원", clarification_question="기간을 알려주세요"))
    result = await _agent(llm, ctx).run("가격 알려줘")
    assert llm.final_calls == 1 and not result.rewritten
