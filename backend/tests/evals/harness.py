"""에이전트 평가 하네스. 실제 LLM과 실제(개발) DB로 질문 세트를 돌려 '항목별 합격/불합격'을 낸다.

하드코딩/과적합 방지용이다: 한 질문만 보고 프롬프트를 고치면 다른 질문이 나빠질 수 있으므로,
변경 전후에 같은 세트를 돌려 합격 항목이 줄지 않았는지 비교한다.
모델 출력은 매번 달라서 문장 비교 대신 '구조적 기대치'(필요한 Tool, 블록, 되묻기 여부, 숫자 경고, 금지 문구)만 확인한다.
DB는 읽기 전용으로만 쓴다(분석 Tool은 SELECT만 수행)."""

import asyncio
import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from sqlalchemy import select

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


async def run_case(case: Case, llm_factory) -> dict:
    started = time.perf_counter()
    async with SessionLocal() as db:
        cx = (await db.execute(select(Complex).where(Complex.kapt_code == case.complex))).scalar_one_or_none()
        if cx is None:
            return {"id": case.id, "error": f"단지 {case.complex} 없음", "checks": [], "passed": False}
        agent = AnalysisAgent(llm_factory(), AnalysisContext(db=db, complex=cx, user_id=1), complex_id=case.complex)
        try:
            result = await agent.run(case.question)
        except (LLMCallError, AnalysisDataUnavailable) as exc:
            return {"id": case.id, "error": f"{type(exc).__name__}: {exc}", "checks": [], "passed": False}
    elapsed = time.perf_counter() - started
    checks = evaluate(case, result, elapsed)
    a = result.answer
    return {
        "id": case.id,
        "question": case.question,
        "passed": all(c.passed for c in checks),
        "checks": [asdict(c) for c in checks],
        "tools": [(r.name, r.status) for r in result.tool_runs],
        "supplemented": result.supplemented,
        "blocks": [b["id"] for b in (result.report or {}).get("blocks", [])],
        "verdict": a.verdict,
        "clarification": a.clarification_question,
        "summary": a.summary,
        "detail": a.detail,
        "warnings": result.warnings,
        "elapsed_s": round(elapsed, 1),
        "llm_calls": result.llm_calls,
    }


async def run_all(cases: list[Case], llm_factory, concurrency: int = 3) -> list[dict]:
    sem = asyncio.Semaphore(concurrency)

    async def one(c: Case):
        async with sem:
            return await run_case(c, llm_factory)

    return await asyncio.gather(*(one(c) for c in cases))


def summarize(results: list[dict]) -> str:
    lines = []
    total = sum(len(r["checks"]) for r in results)
    passed = sum(1 for r in results for c in r["checks"] if c["passed"])
    for r in results:
        if r.get("error"):
            lines.append(f"ERR  {r['id']:<22} {r['error']}")
            continue
        bad = [c for c in r["checks"] if not c["passed"]]
        mark = "PASS" if not bad else "FAIL"
        lines.append(f"{mark} {r['id']:<22} {sum(c['passed'] for c in r['checks'])}/{len(r['checks'])} · {r['elapsed_s']}s · tools={[t[0] for t in r['tools']]}")
        for c in bad:
            lines.append(f"       - {c['name']} {c['detail']}")
    lines.append(f"\n케이스 {sum(1 for r in results if r['passed'])}/{len(results)} 통과 · 항목 {passed}/{total}")
    return "\n".join(lines)


def compare(baseline: list[dict], current: list[dict]) -> str:
    """항목 단위로 전후를 비교한다. 좋아진 것/나빠진 것만 출력."""
    base = {(r["id"], c["name"]): c["passed"] for r in baseline for c in r["checks"]}
    cur = {(r["id"], c["name"]): c["passed"] for r in current for c in r["checks"]}
    worse = [k for k in cur if k in base and base[k] and not cur[k]]
    better = [k for k in cur if k in base and not base[k] and cur[k]]
    out = [f"나빠진 항목 {len(worse)}개, 좋아진 항목 {len(better)}개"]
    out += [f"  ▼ {i} · {n}" for i, n in worse] + [f"  ▲ {i} · {n}" for i, n in better]
    return "\n".join(out)


def save(results: list[dict], name: str) -> Path:
    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / f"{name}.json"
    path.write_text(json.dumps(results, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return path
