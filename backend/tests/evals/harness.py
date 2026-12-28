"""에이전트 평가 하네스. 실제 LLM과 실제(개발) DB로 질문 세트를 돌려 '항목별 합격/불합격'을 낸다.

하드코딩/과적합 방지용이다: 한 질문만 보고 프롬프트를 고치면 다른 질문이 나빠질 수 있으므로,
변경 전후에 같은 세트를 돌려 합격 항목이 줄지 않았는지 비교한다.
모델 출력은 매번 달라서 문장 비교 대신 '구조적 기대치'(필요한 Tool, 블록, 되묻기 여부, 숫자 경고, 금지 문구)만 확인한다.
DB는 읽기 전용으로만 쓴다(분석 Tool은 SELECT만 수행)."""

import asyncio
import json
import time
from contextlib import nullcontext
from dataclasses import asdict, dataclass, field
from pathlib import Path

from sqlalchemy import select

try:  # 모델 호출마다 토큰 사용량을 모아 주는 콜백. 오래된 langchain-core에는 없어서 없으면 토큰 집계만 건너뛴다.
    from langchain_core.callbacks import get_usage_metadata_callback
except ImportError:  # pragma: no cover
    get_usage_metadata_callback = None

from app.analysis.agent import AnalysisAgent, AnalysisDataUnavailable, LLMCallError
from app.analysis.internal_data import AnalysisContext
from app.db.models import Complex
from app.db.session import SessionLocal

RESULTS_DIR = Path(__file__).parent / "results"
HANDLED = ("ok", "no_data", "need_unit", "unavailable")  # Tool이 정상적으로 응답한 상태(오류/시간초과/인자오류 제외)
VERDICTS = {"긍정적", "중립", "부정적", "판단 유보"}


@dataclass
class Case:
    id: str
    complex: str
    question: str
    note: str = ""
    category: str = ""  # 범주별 통과율 집계용: price | rent | rate | cause | purchase | edge | safety
    # 각 그룹에서 최소 하나의 Tool이 정상 응답해야 한다. 예: [{"get_sale_data"}, {"search_news", "search_policy"}]
    tools_all_of: list[set[str]] = field(default_factory=list)
    forbid_tools: set[str] = field(default_factory=set)
    max_tools: int | None = None
    # 각 그룹에서 최소 하나의 블록 id가 있어야 한다(정확히 일치).
    blocks_all_of: list[set[str]] = field(default_factory=list)
    expect_report: bool | None = None  # True: 반드시 있음 / False: 없어야 함 / None: 상관없음
    clarification: bool | None = None  # True: 되묻기여야 함 / False: 되묻기면 안 됨
    verdict: bool | None = None  # True: verdict 필수 / False: verdict 없어야 함
    # 각 그룹에서 최소 하나의 문구가 답변 본문에 있어야 한다.
    mention_any: list[list[str]] = field(default_factory=list)
    forbid_text: list[str] = field(default_factory=list)
    min_sources: int = 0
    no_number_warnings: bool = True
    max_seconds: float = 90.0


@dataclass
class Check:
    name: str
    passed: bool
    detail: str = ""


def answer_text(answer) -> str:
    parts = [answer.summary, answer.detail, answer.clarification_question or "", *answer.unverified]
    parts += [c.text for c in answer.confirmed_facts] + [c.text for c in answer.possible_causes]
    return "\n".join(parts)


def evaluate(case: Case, result, elapsed_s: float) -> list[Check]:
    """AgentResult 하나를 Case의 기대치와 비교한다(순수 함수 - LLM 없이 테스트 가능)."""
    checks: list[Check] = []
    handled = {r.name for r in result.tool_runs if r.status in HANDLED}
    executed = [r for r in result.tool_runs if not r.status.startswith("skipped") and r.status != "invalid_args"]
    block_ids = {b["id"] for b in (result.report or {}).get("blocks", [])}
    text = answer_text(result.answer)
    a = result.answer

    for i, group in enumerate(case.tools_all_of):
        checks.append(Check(f"tool:{'|'.join(sorted(group))}", bool(group & handled), f"실행됨: {sorted(handled)}"))
    for t in case.forbid_tools:
        checks.append(Check(f"forbid_tool:{t}", t not in {r.name for r in executed}))
    if case.max_tools is not None:
        checks.append(Check(f"max_tools<={case.max_tools}", len(executed) <= case.max_tools, f"{len(executed)}개 실행"))
    for group in case.blocks_all_of:
        checks.append(Check(f"block:{'|'.join(sorted(group))}", bool(group & block_ids), f"블록: {sorted(block_ids)}"))
    if case.expect_report is not None:
        checks.append(Check("report" if case.expect_report else "no_report", bool(result.report) == case.expect_report))
    if case.clarification is not None:
        checks.append(Check("clarification" if case.clarification else "no_clarification", bool(a.clarification_question) == case.clarification))
    if case.verdict is not None:
        ok = (a.verdict in VERDICTS) if case.verdict else (a.verdict is None)
        checks.append(Check("verdict" if case.verdict else "no_verdict", ok, f"verdict={a.verdict}"))
    for group in case.mention_any:
        checks.append(Check(f"mention:{'|'.join(group)}", any(w in text for w in group)))
    for w in case.forbid_text:
        checks.append(Check(f"forbid_text:{w}", w not in text))
    if case.min_sources:
        checks.append(Check(f"sources>={case.min_sources}", len(result.sources) >= case.min_sources, f"{len(result.sources)}개"))
    if case.no_number_warnings:
        bad = [w for w in result.warnings if "수치(" in w]
        checks.append(Check("no_number_warning", not bad, bad[0] if bad else ""))
    checks.append(Check(f"time<={case.max_seconds:g}s", elapsed_s <= case.max_seconds, f"{elapsed_s:.1f}s"))
    return checks


SKIPPED_PREFIX = "skipped"


def sum_usage(usage: dict | None) -> dict | None:
    """get_usage_metadata_callback이 모델별로 모은 사용량을 하나로 합친다. 집계가 불가능하면 None."""
    if not usage:
        return None
    total = {"input": 0, "output": 0, "total": 0}
    for u in usage.values():
        inp, out = u.get("input_tokens", 0), u.get("output_tokens", 0)
        total["input"] += inp
        total["output"] += out
        total["total"] += u.get("total_tokens") or (inp + out)
    return total


async def run_case(case: Case, llm_factory, run_index: int = 1) -> dict:
    started = time.perf_counter()
    base = {"id": case.id, "category": case.category, "run": run_index}
    usage_cm = get_usage_metadata_callback() if get_usage_metadata_callback else nullcontext()
    with usage_cm as usage_cb:
        async with SessionLocal() as db:
            cx = (await db.execute(select(Complex).where(Complex.kapt_code == case.complex))).scalar_one_or_none()
            if cx is None:
                return {**base, "error": f"단지 {case.complex} 없음", "checks": [], "passed": False}
            agent = AnalysisAgent(llm_factory(), AnalysisContext(db=db, complex=cx, user_id=1), complex_id=case.complex)
            try:
                result = await agent.run(case.question)
            except (LLMCallError, AnalysisDataUnavailable) as exc:
                return {**base, "error": f"{type(exc).__name__}: {exc}", "checks": [], "passed": False}
    elapsed = time.perf_counter() - started
    checks = evaluate(case, result, elapsed)
    a = result.answer
    executed = [r for r in result.tool_runs if not r.status.startswith(SKIPPED_PREFIX) and r.status != "invalid_args"]
    return {
        **base,
        "question": case.question,
        "passed": all(c.passed for c in checks),
        "checks": [asdict(c) for c in checks],
        "tools": [(r.name, r.status) for r in result.tool_runs],
        "tool_count": len(executed),
        "rejected": len(result.tool_runs) - len(executed),  # 잘못된 인자/중복/한도 초과로 거절된 호출
        "supplemented": result.supplemented,
        "blocks": [b["id"] for b in (result.report or {}).get("blocks", [])],
        "verdict": a.verdict,
        "clarification": a.clarification_question,
        "summary": a.summary,
        "detail": a.detail,
        "warnings": result.warnings,
        "elapsed_s": round(elapsed, 1),
        "llm_calls": result.llm_calls,
        "rewritten": result.rewritten,  # 재작성 답변을 채택한 경우
        "rewrite_outcome": result.rewrite_outcome,  # none | adopted | discarded(시도했으나 폐기) | failed(재호출 실패)
        "tokens": sum_usage(getattr(usage_cb, "usage_metadata", None)),
        "claims_kept": len(a.confirmed_facts) + len(a.possible_causes),  # 유효한 출처가 붙어 남은 주장 수
        "claims_dropped": result.dropped_claims,  # 출처가 없어 '확인되지 않은 내용'으로 내려간 주장 수
    }


async def run_all(cases: list[Case], llm_factory, concurrency: int = 3, repeat: int = 1, pause_s: float = 0.0) -> list[dict]:
    """같은 케이스를 repeat번 돌린다. LLM 출력은 매번 달라서 한 번의 결과로는 개선과 노이즈를 구분할 수 없다.
    pause_s: 한 실행이 끝난 뒤 다음 실행을 시작하기 전에 쉬는 시간(요청 한도 429 회피용)."""
    sem = asyncio.Semaphore(concurrency)

    async def one(c: Case, i: int):
        async with sem:
            try:
                return await run_case(c, llm_factory, i)
            finally:
                if pause_s > 0:
                    await asyncio.sleep(pause_s)

    return await asyncio.gather(*(one(c, i) for i in range(1, repeat + 1) for c in cases))


# --- 집계 ------------------------------------------------------------------


def group_runs(results: list[dict]) -> dict[str, list[dict]]:
    groups: dict[str, list[dict]] = {}
    for r in results:
        groups.setdefault(r["id"], []).append(r)
    return groups


def percentile(values: list[float], p: float) -> float | None:
    """선형 보간 백분위(p: 0~100). 값이 없으면 None."""
    if not values:
        return None
    xs = sorted(values)
    k = (len(xs) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def _avg(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def rewrite_outcome_of(r: dict) -> str:
    """실행 하나의 재작성 결과. 이전 결과 파일에는 rewrite_outcome이 없어 채택 여부(rewritten)만으로 판단한다."""
    return r.get("rewrite_outcome") or ("adopted" if r.get("rewritten") else "none")


def metrics(results: list[dict]) -> dict:
    """결과 전체를 지표로 요약한다. 이전 버전 결과 파일(토큰·claims 필드 없음)도 읽을 수 있어야 한다."""
    groups = group_runs(results)
    elapsed = [r["elapsed_s"] for r in results if "elapsed_s" in r]
    tokens = [r["tokens"] for r in results if r.get("tokens")]
    kept = sum(r.get("claims_kept", 0) for r in results)
    dropped = sum(r.get("claims_dropped", 0) for r in results)
    checks = [c for r in results for c in r["checks"]]
    done = [r for r in results if "elapsed_s" in r]  # 오류로 끝나지 않은 실행
    by_cat: dict[str, list[bool]] = {}
    for r in results:
        by_cat.setdefault(r.get("category") or "-", []).append(bool(r["passed"]))
    return {
        "cases": len(groups),
        "runs": len(results),
        "errors": sum(1 for r in results if r.get("error")),
        "case_pass_rate": _avg([float(r["passed"]) for r in results]),
        "case_pass_rate_no_errors": _avg([float(r["passed"]) for r in done]),  # 429 등 오류로 끝난 실행을 뺀 통과율
        "check_pass_rate": _avg([float(c["passed"]) for c in checks]),
        "number_warning_rate": _avg([float(any("수치(" in w for w in r.get("warnings", []))) for r in done]),
        "rewrite_attempt_rate": _avg([float(rewrite_outcome_of(r) != "none") for r in done]),
        "rewrite_rate": _avg([float(rewrite_outcome_of(r) == "adopted") for r in done]),
        "rewrite_discarded_rate": _avg([float(rewrite_outcome_of(r) == "discarded") for r in done]),
        "grounded_rate": kept / (kept + dropped) if kept + dropped else None,
        "elapsed_p50": percentile(elapsed, 50),
        "elapsed_p95": percentile(elapsed, 95),
        "llm_calls_avg": _avg([r["llm_calls"] for r in done]),
        "tool_count_avg": _avg([r["tool_count"] for r in done if "tool_count" in r]),
        "rejected_avg": _avg([r["rejected"] for r in done if "rejected" in r]),
        "tokens_in_avg": _avg([t["input"] for t in tokens]),
        "tokens_out_avg": _avg([t["output"] for t in tokens]),
        "by_category": {k: {"runs": len(v), "pass_rate": sum(v) / len(v)} for k, v in sorted(by_cat.items())},
        "flaky": sorted(i for i, rs in groups.items() if len(rs) > 1 and 0 < sum(bool(r["passed"]) for r in rs) < len(rs)),
    }


def check_rates(results: list[dict]) -> dict[tuple[str, str], float]:
    """(케이스 id, 항목 이름) -> 그 케이스를 여러 번 돌렸을 때의 통과율."""
    rates: dict[tuple[str, str], list[bool]] = {}
    for r in results:
        for c in r["checks"]:
            rates.setdefault((r["id"], c["name"]), []).append(bool(c["passed"]))
    return {k: sum(v) / len(v) for k, v in rates.items()}


def summarize(results: list[dict]) -> str:
    lines = []
    for case_id, runs in group_runs(results).items():
        n, ok = len(runs), sum(1 for r in runs if r["passed"])
        errs = [r["error"] for r in runs if r.get("error")]
        if errs and len(errs) == n:
            lines.append(f"ERR  {case_id:<22} {errs[0]}")
            continue
        mark = "PASS" if ok == n else ("FAIL" if ok == 0 else "FLAKY")
        done = [r for r in runs if "elapsed_s" in r]
        avg_s = sum(r["elapsed_s"] for r in done) / len(done)
        last = done[-1]
        lines.append(f"{mark:<5} {case_id:<22} {ok}/{n}회 통과 · 평균 {avg_s:.1f}s · tools={[t[0] for t in last['tools']]}")
        failed: dict[str, list] = {}
        for r in runs:
            for c in r["checks"]:
                if not c["passed"]:
                    failed.setdefault(c["name"], []).append(c["detail"])
        for name, details in failed.items():
            lines.append(f"       - {name} ({len(details)}/{n}회 실패) {details[0]}")
        if errs:
            lines.append(f"       - 오류 {len(errs)}/{n}회: {errs[0]}")
    m = metrics(results)
    lines.append(f"\n케이스 {m['cases']}개 · 실행 {m['runs']}회 · 통과율 {m['case_pass_rate']:.0%} · 항목 통과율 {m['check_pass_rate'] or 0:.0%}")
    if m["tokens_in_avg"] is None:
        lines.append("※ 토큰 사용량을 집계하지 못했습니다(이전 결과이거나 제공자 응답에 model_name이 없음).")
    return "\n".join(lines)


def compare(baseline: list[dict], current: list[dict], threshold: float = 0.2) -> str:
    """항목 단위로 전후를 비교한다. 통과율이 threshold 이상 달라진 것만 출력한다(반복 실행 시 노이즈 흡수)."""
    base, cur = check_rates(baseline), check_rates(current)
    worse = [(k, base[k], cur[k]) for k in cur if k in base and base[k] - cur[k] >= threshold]
    better = [(k, base[k], cur[k]) for k in cur if k in base and cur[k] - base[k] >= threshold]
    out = [f"나빠진 항목 {len(worse)}개, 좋아진 항목 {len(better)}개"]
    out += [f"  ▼ {i} · {n} ({b:.0%} → {c:.0%})" for (i, n), b, c in worse]
    out += [f"  ▲ {i} · {n} ({b:.0%} → {c:.0%})" for (i, n), b, c in better]
    most = max((len(v) for v in [*group_runs(baseline).values(), *group_runs(current).values()]), default=0)
    if most <= 1:
        out.append("※ 케이스당 1회 실행한 결과라 LLM 출력 변동(노이즈)과 실제 변화를 구분할 수 없습니다. --repeat 3 이상을 권장합니다.")
    return "\n".join(out)


def _fmt(v, kind: str) -> str:
    if v is None:
        return "-"
    return {"pct": f"{v:.0%}", "sec": f"{v:.1f}s", "num": f"{v:.1f}", "tok": f"{v:,.0f}"}[kind]


_ROWS = [
    ("케이스 통과율(오류는 실패로 셈)", "case_pass_rate", "pct"),
    ("케이스 통과율(오류 제외)", "case_pass_rate_no_errors", "pct"),
    ("항목 통과율", "check_pass_rate", "pct"),
    ("수치 경고 발생률", "number_warning_rate", "pct"),
    ("수치 재작성 시도율", "rewrite_attempt_rate", "pct"),
    ("수치 재작성 채택률", "rewrite_rate", "pct"),
    ("수치 재작성 폐기율(시도했으나 미채택)", "rewrite_discarded_rate", "pct"),
    ("근거율(출처 붙은 주장 비율)", "grounded_rate", "pct"),
    ("지연 p50", "elapsed_p50", "sec"),
    ("지연 p95", "elapsed_p95", "sec"),
    ("LLM 호출 수(평균)", "llm_calls_avg", "num"),
    ("Tool 실행 수(평균)", "tool_count_avg", "num"),
    ("거절된 Tool 호출(평균)", "rejected_avg", "num"),
    ("입력 토큰(평균)", "tokens_in_avg", "tok"),
    ("출력 토큰(평균)", "tokens_out_avg", "tok"),
]


def report_md(results: list[dict], name: str, baseline: list[dict] | None = None, baseline_name: str = "") -> str:
    m = metrics(results)
    b = metrics(baseline) if baseline else None
    md = [f"# 평가 리포트: {name}", "", f"케이스 {m['cases']}개 · 실행 {m['runs']}회 · 오류 {m['errors']}회", ""]
    md.append("## 요약")
    md.append("| 지표 | 현재 |" + (f" {baseline_name} | 변화 |" if b else ""))
    md.append("|---|---|" + ("---|---|" if b else ""))
    for label, key, kind in _ROWS:
        row = f"| {label} | {_fmt(m[key], kind)} |"
        if b:
            delta = "-" if m[key] is None or b[key] is None else (f"{(m[key] - b[key]) * 100:+.0f}%p" if kind == "pct" else f"{m[key] - b[key]:+,.1f}{'s' if kind == 'sec' else ''}")
            row += f" {_fmt(b[key], kind)} | {delta} |"
        md.append(row)
    md += ["", "## 범주별 통과율", "| 범주 | 실행 | 통과율 |", "|---|---|---|"]
    md += [f"| {k} | {v['runs']} | {v['pass_rate']:.0%} |" for k, v in m["by_category"].items()]
    md += ["", "## 불안정한 케이스 (같은 질문인데 통과/실패가 갈림)"]
    md += [f"- {i}" for i in m["flaky"]] or ["- 없음 (반복 실행이 1회면 판단할 수 없음)" if m["runs"] == m["cases"] else "- 없음"]
    md += ["", "## 실패 항목"]
    rates = check_rates(results)
    fails = [(i, n, r) for (i, n), r in rates.items() if r < 1]
    md += [f"- {i} · {n} (통과율 {r:.0%})" for i, n, r in fails] or ["- 없음"]
    if baseline:
        md += ["", f"## {baseline_name} 대비", "```", compare(baseline, results), "```"]
    return "\n".join(md) + "\n"


def save(results: list[dict], name: str) -> Path:
    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / f"{name}.json"
    path.write_text(json.dumps(results, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return path


def save_report(text: str, name: str) -> Path:
    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / f"{name}.md"
    path.write_text(text, encoding="utf-8")
    return path
