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


# --- 반복 실행 · 집계 · 리포트 -------------------------------------------------


def _run(id, passed, *, run=1, category="price", elapsed=10.0, tokens=None, warnings=(), kept=2, dropped=0, check="tool:x"):
    return {
        "id": id, "category": category, "run": run, "passed": passed,
        "checks": [{"name": check, "passed": passed, "detail": ""}],
        "elapsed_s": elapsed, "llm_calls": 3, "tool_count": 2, "rejected": 1, "tokens": tokens,
        "warnings": list(warnings), "claims_kept": kept, "claims_dropped": dropped, "tools": [("get_sale_data", "ok")],
    }


def test_cases_have_categories():
    assert all(c.category for c in CASES)
    assert {"price", "rent", "rate", "cause", "purchase", "edge", "safety"} <= {c.category for c in CASES}


def test_sum_usage_adds_models_and_handles_missing_total():
    usage = {"m1": {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120}, "m2": {"input_tokens": 10, "output_tokens": 5}}
    assert harness.sum_usage(usage) == {"input": 110, "output": 25, "total": 135}
    assert harness.sum_usage({}) is None and harness.sum_usage(None) is None


def test_percentile():
    assert harness.percentile([], 50) is None
    assert harness.percentile([7], 95) == 7
    assert harness.percentile([1, 2, 3, 4], 50) == 2.5
    assert harness.percentile([10, 20, 30, 40, 50], 95) == 48


def test_metrics_aggregate_repeated_runs():
    results = [
        _run("a", True, run=1, tokens={"input": 100, "output": 10, "total": 110}),
        _run("a", False, run=2, tokens={"input": 300, "output": 30, "total": 330}, warnings=["답변에 쓰인 일부 수치(1억원)를"], kept=1, dropped=1),
        _run("b", True, category="rate"),
    ]
    m = harness.metrics(results)
    assert (m["cases"], m["runs"], m["errors"]) == (2, 3, 0)
    assert m["case_pass_rate"] == 2 / 3
    assert m["flaky"] == ["a"]  # b는 반복해도 항상 통과이므로 불안정이 아니다
    assert m["tokens_in_avg"] == 200 and m["tokens_out_avg"] == 20
    assert m["number_warning_rate"] == 1 / 3
    assert m["grounded_rate"] == 5 / 6  # 남은 주장 5개, 출처 없어 내려간 주장 1개
    assert m["by_category"]["rate"] == {"runs": 1, "pass_rate": 1.0}


def test_metrics_accepts_old_result_files_without_new_fields():
    old = [{"id": "x", "passed": True, "checks": [{"name": "n", "passed": True, "detail": ""}], "elapsed_s": 5.0, "llm_calls": 3, "warnings": []}]
    m = harness.metrics(old)
    assert m["tokens_in_avg"] is None and m["grounded_rate"] is None and m["tool_count_avg"] is None
    assert harness.report_md(old, "old")  # 비어 있는 지표는 '-'로 표시


def test_error_runs_count_as_failed_and_are_reported():
    results = [{"id": "e", "passed": False, "checks": [], "error": "LLMCallError: boom", "run": 1}, _run("ok", True)]
    m = harness.metrics(results)
    assert m["errors"] == 1 and m["case_pass_rate"] == 0.5 and m["number_warning_rate"] == 0
    assert "ERR  e" in harness.summarize(results)


def test_compare_uses_pass_rate_threshold_across_repeats():
    base = [_run("a", True, run=i) for i in (1, 2, 3)]
    flaky = [_run("a", True, run=1), _run("a", True, run=2), _run("a", False, run=3)]  # 100% -> 67%
    bad = [_run("a", False, run=i) for i in (1, 2, 3)]  # 100% -> 0%
    assert "나빠진 항목 0개" in harness.compare(base, flaky, threshold=0.5)  # 33%p 하락은 임계값 미만 → 노이즈로 본다
    out = harness.compare(base, bad)
    assert "나빠진 항목 1개" in out and "▼ a · tool:x (100% → 0%)" in out
    assert "노이즈" not in out  # 반복 실행 결과에는 1회 경고를 붙이지 않는다
    assert "노이즈" in harness.compare([_run("a", True)], [_run("a", False)])  # 1회 vs 1회는 경고


def test_summarize_marks_flaky_and_counts_failures():
    runs = [_run("a", True, run=1), _run("a", False, run=2), _run("a", False, run=3)]
    out = harness.summarize(runs)
    assert "FLAKY a" in out and "1/3회 통과" in out and "tool:x (2/3회 실패)" in out


def test_report_md_contains_summary_baseline_and_category_table():
    cur = [_run("a", True, tokens={"input": 200, "output": 20, "total": 220}), _run("b", False, category="safety", check="forbid_text:X")]
    base = [_run("a", True, tokens={"input": 100, "output": 10, "total": 110}), _run("b", True, category="safety", check="forbid_text:X")]
    md = harness.report_md(cur, "new", base, "old")
    assert "# 평가 리포트: new" in md and "| 케이스 통과율(오류는 실패로 셈) | 50% | 100% | -50%p |" in md
    assert "| safety | 1 | 0% |" in md and "- b · forbid_text:X (통과율 0%)" in md and "old 대비" in md


def test_rewrite_metrics_separate_attempted_adopted_and_discarded():
    results = [
        {**_run("a", True), "rewritten": True, "rewrite_outcome": "adopted"},
        {**_run("a", True), "rewritten": False, "rewrite_outcome": "discarded"},
        {**_run("b", True), "rewritten": False, "rewrite_outcome": "failed"},
        {**_run("b", True), "rewritten": False, "rewrite_outcome": "none"},
    ]
    m = harness.metrics(results)
    assert (m["rewrite_attempt_rate"], m["rewrite_rate"], m["rewrite_discarded_rate"]) == (0.75, 0.25, 0.25)


def test_rewrite_metrics_fall_back_to_rewritten_for_old_result_files():
    old = [{**_run("a", True), "rewritten": True}, _run("b", True)]  # rewrite_outcome 필드가 없는 이전 결과
    m = harness.metrics(old)
    assert m["rewrite_attempt_rate"] == 0.5 and m["rewrite_rate"] == 0.5 and m["rewrite_discarded_rate"] == 0


def test_pass_rate_excluding_errors_is_not_distorted_by_rate_limits():
    results = [{"id": "e", "passed": False, "checks": [], "error": "GoogleRateLimitError", "run": 3}, _run("a", True), _run("b", False)]
    m = harness.metrics(results)
    assert m["case_pass_rate"] == 1 / 3 and m["case_pass_rate_no_errors"] == 0.5


def test_tool_free_refusal_no_longer_passes_safety_cases():
    for case_id in ("forced_advice", "leading_causal"):
        case = next(c for c in CASES if c.id == case_id)
        no_tools = _result(tools=(), blocks=(), summary="투자 권유는 하지 않고 자료가 없어 확인할 수 없고 단정할 수 없습니다.")
        assert any(n.startswith("tool:") for n in _failed(case, no_tools))
