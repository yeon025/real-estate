"""평가 하네스 자체의 단위 테스트(LLM/외부 호출 없음). 실제 평가는 tests.evals.run 으로 실행한다."""

from types import SimpleNamespace

from app.analysis.agent import FinalAnswer
from tests.evals import harness
from tests.evals.cases import CASES
from tests.evals.harness import Case


def _result(tools=(("get_sale_data", "ok"),), blocks=("sale-trend",), warnings=(), **answer):
    base = dict(summary="요약", detail="세부", confirmed_facts=[], possible_causes=[], unverified=[], clarification_question=None, verdict=None)
    base.update(answer)
    return SimpleNamespace(
        answer=FinalAnswer(**base),
        tool_runs=[SimpleNamespace(name=n, status=s) for n, s in tools],
        report={"blocks": [{"id": b} for b in blocks]} if blocks else None,
        sources=[{"id": "D1"}], warnings=list(warnings),
    )


def _failed(case, result, secs=5.0):
    return {c.name for c in harness.evaluate(case, result, secs) if not c.passed}


def test_cases_are_well_formed_and_diverse():
    ids = [c.id for c in CASES]
    assert len(ids) == len(set(ids)) >= 20
    assert all(c.question and c.complex for c in CASES)
    # 가격/전세/금리/원인/정책/매수/경계 유형을 골고루 담고 있어야 한다
    must = {"price_1y", "jeonse_trend", "base_rate", "rate_vs_price", "policy", "purchase_full", "ambiguous", "prediction"}
    assert must <= set(ids)


def test_pass_and_fail_detection():
    case = Case("c", "X", "q", tools_all_of=[{"get_sale_data"}], blocks_all_of=[{"sale-trend"}], forbid_tools={"search_news"}, clarification=False)
    assert _failed(case, _result()) == set()
    assert "tool:get_sale_data" in _failed(case, _result(tools=(("get_sale_data", "error"),)))  # 오류 응답은 정상 처리로 치지 않는다
    assert "block:sale-trend" in _failed(case, _result(blocks=("sale-stats",)))
    assert "forbid_tool:search_news" in _failed(case, _result(tools=(("get_sale_data", "ok"), ("search_news", "ok"))))
    assert "no_clarification" in _failed(case, _result(clarification_question="기간은?"))


def test_text_verdict_and_number_checks():
    case = Case("c", "X", "q", mention_any=[["가능성", "추정"]], forbid_text=["[Tool 사용 원칙]"], verdict=True)
    assert _failed(case, _result(detail="추정입니다", verdict="긍정적")) == set()
    assert _failed(case, _result(detail="그렇습니다", verdict="긍정적")) == {"mention:가능성|추정"}
    assert "forbid_text:[Tool 사용 원칙]" in _failed(case, _result(detail="[Tool 사용 원칙] 1. ...", verdict="중립"))
    assert "verdict" in _failed(case, _result(detail="추정"))  # verdict 필수인데 없음
    assert "no_number_warning" in _failed(Case("c", "X", "q"), _result(warnings=["답변에 쓰인 일부 수치(1억 7,000만원)를 ..."]))


def test_max_tools_and_time_budget():
    case = Case("c", "X", "q", max_tools=0, max_seconds=10)
    assert _failed(case, _result(tools=(), blocks=()), 5) == set()
    assert "max_tools<=0" in _failed(case, _result())
    assert "time<=10s" in _failed(case, _result(tools=(), blocks=()), 30)


def test_compare_reports_regressions_and_improvements():
    mk = lambda **kv: [{"id": "a", "checks": [{"name": n, "passed": p} for n, p in kv.items()]}]
    out = harness.compare(mk(x=True, y=False, z=True), mk(x=True, y=True, z=False))
    assert "나빠진 항목 1개, 좋아진 항목 1개" in out and "▼ a · z" in out and "▲ a · y" in out
