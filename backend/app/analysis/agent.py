"""AI 분석 에이전트 오케스트레이터. LangGraph 없이 평범한 async 반복문으로 흐름을 관리한다.

  질문 -> LLM이 Tool 선택 -> 백엔드가 실행 -> 결과를 LLM에게 돌려줌 -> (추가 조사 필요하면 반복) -> 최종 답변

LLM은 Tool '호출 요청'만 할 수 있다. 호출 횟수/시간/중복/외부 API 예산은 프롬프트가 아니라 이 코드가 강제한다."""

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from datetime import date

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.analysis import tools as tool_defs
from app.analysis.internal_data import AnalysisContext, ToolArgumentError, describe_coverage
from app.analysis.llm import LLM_TRANSIENT_CODES, error_code
from app.analysis.money import format_money_text
from app.analysis.report import build_report
from app.analysis.supplement import missing_calls
from app.analysis.verify import find_unverified, scale_hints, verify_numbers
from app.config import settings
from app.logging_config import get_request_id

logger = logging.getLogger("app")

FINAL_RESERVE_SEC = 25.0  # 최종 답변 생성을 위해 남겨 두는 시간. 이보다 적게 남으면 더 이상 Tool을 호출하지 않는다.
MAX_TOOL_CHARS = 15000
MAX_INVALID_ATTEMPTS = 6  # 잘못된 인자/중복/한도 초과로 거절된 호출이 이만큼 쌓이면 더 호출하지 않는다.


class LLMCallError(Exception):
    """LLM API 호출 자체가 실패함 (Tool 실패와 구분)."""


class AgentTimeout(Exception):
    """전체 실행 시간 제한 초과."""


class AnalysisDataUnavailable(Exception):
    """핵심 데이터를 하나도 얻지 못해 분석할 수 없음."""


# --- 최종 답변 스키마 (필드는 모두 required: OpenAI strict structured output 호환) ---


class Claim(BaseModel):
    text: str = Field(description="한 문장짜리 주장/사실")
    source_ids: list[str] = Field(description="근거로 삼은 Tool 결과의 source_id 목록 (예: ['D1','N2']). 근거가 없으면 빈 배열")


class FinalAnswer(BaseModel):
    summary: str = Field(description="핵심 결론 2~3문장")
    detail: str = Field(description="세부 분석. 수치는 Tool 결과에 있는 값만 사용. 사실과 해석을 구분해서 서술")
    confirmed_facts: list[Claim] = Field(description="확인된 사실: DB 거래 통계, 공식 경제지표, 공식 정책 자료, 출처가 있는 기사 내용")
    possible_causes: list[Claim] = Field(description="분석·해석: 가능성이 있는 요인. 인과를 단정하는 표현 금지('~했을 가능성이 있다' 수준). 질문이 원인·이유를 묻거나 Tool 근거로 뒷받침되는 요인이 있을 때만 채우고, 그렇지 않으면 빈 배열")
    unverified: list[str] = Field(description="확인할 수 없는 내용: 자료 부족, 검증 못한 출처, 인과 확정 불가, 실패한 조회")
    clarification_question: str | None = Field(
        description="질문이 모호해 분석할 수 없을 때 사용자에게 되물을 질문. 분석이 가능하면 null"
    )
    verdict: str | None = Field(
        description="Tool 결과의 answer_guide가 판단 라벨(verdict)을 요구할 때만 그 지침에 따른 라벨. 요구하지 않으면 null"
    )


@dataclass
class ToolRun:
    name: str
    args: dict
    status: str  # ok | no_data | need_unit | unavailable | error | timeout | invalid_args | skipped_duplicate | skipped_limit
    duration_ms: int = 0
    note: str | None = None


@dataclass
class AgentResult:
    answer: FinalAnswer
    sources: list[dict]
    tool_runs: list[ToolRun]
    llm_calls: int
    followup_calls: int
    elapsed_ms: int
    warnings: list[str] = field(default_factory=list)
    dropped_claims: int = 0
    report: dict | None = None
    supplemented: list[str] = field(default_factory=list)
    rewritten: bool = False  # 확인되지 않은 수치가 있어 최종 답변을 다시 쓴 경우(재작성 답변을 채택한 경우)
    rewrite_outcome: str = "none"  # none(시도 안 함) | adopted(채택) | discarded(미확인 수치가 줄지 않아 폐기) | failed(재호출 실패)


def _system_prompt(ctx: AnalysisContext, coverage: dict, settings_) -> str:
    c = ctx.complex
    cov = lambda d: f"{d['count']}건 ({d['from']} ~ {d['to']})" if d["count"] else "데이터 없음"
    return f"""당신은 한국 아파트 시세 분석 에이전트입니다. 오늘 날짜는 {date.today().isoformat()}입니다.
사용자가 선택한 단지에 대한 질문에, Tool로 수집한 자료만 근거로 답합니다.

[분석 대상 단지]
- 단지명: {c.name}
- 주소: {c.address or '정보 없음'}
- 세대수: {c.households or '정보 없음'}, 사용승인일: {c.built_date or '정보 없음'}
- 내부 DB 보유 현황: 매매 {cov(coverage['sale'])} / 전세 {cov(coverage['jeonse'])} / 월세 {cov(coverage['wolse'])}
- 보유 전용면적(㎡): {', '.join(str(a) for a in coverage['areas']) or '없음'}

[Tool 사용 원칙]
1. 질문에 필요한 Tool만 호출하세요. 모든 Tool을 매번 호출하지 마세요. 예: 금리만 묻는 질문은 get_economic_data만, 전세가격 변화는 get_rent_data 위주.
2. 수치(가격, 거래량, 변동률, 금리)는 반드시 Tool 결과의 값만 사용하세요. 직접 계산해서 만들어 내지 마세요.
3. 첫 Tool 결과를 받은 뒤 근거가 충분한지 판단하세요. 부족하면 검색어/기간을 바꿔 추가 조사를 하되, 추가 호출은 총 {settings_.AGENT_MAX_FOLLOWUP_CALLS}회까지만 허용됩니다(코드로 강제). 같은 인자의 반복 호출은 거절됩니다.
   - 가격이 크게 움직인 시점을 찾았다면 그 시기로 뉴스/정책/금리를 다시 조회하세요. 정책은 search_policy의 around_date에 그 날짜를 넣으면 전 부처 정책 기사를 확인할 수 있습니다.
4. 사용자가 기간을 말하지 않았다면 임의로 기간을 확정하지 마세요. 보유 데이터 범위와 질문 맥락으로 합리적으로 정할 수 있으면(예: '최근' = 최근 1년) 정하고 그 기간을 답변에 밝히세요. 도저히 판단할 수 없으면 Tool을 호출하지 말고 되묻는 질문을 하세요.
5. Tool 결과의 notes(표본 부족, 데이터 없음, 시행일 미확인 등)를 반드시 존중하세요. 거래 표본이 적으면 단순 평균으로 가격 변동을 단정하지 마세요.

[답변 원칙]
- 확인된 사실 / 분석·해석 / 확인할 수 없는 내용을 구분하세요.
- 분석·해석(possible_causes)은 질문이 원인·이유를 묻거나, 뉴스·정책·금리 같은 Tool 근거로 뒷받침되는 요인이 있을 때만 쓰세요. 그렇지 않으면(예: 매수 시점 평가, 단순 시세 조회) 빈 배열로 두세요. summary·detail·확인된 사실에서 이미 한 말을 해석으로 다시 쓰지 마세요.
- 뉴스나 정책이 가격 변동과 같은 시기에 있었다는 이유만으로 원인이라고 단정하지 마세요.
- Tool 결과에 answer_guide가 있으면 그 지침(인용 방법, 답변 순서, 반드시 밝힐 한계)을 따르세요. 결과에 *_text 필드가 있으면 숫자를 직접 변환하지 말고 그대로 쓰세요.
- 일부 Tool이 실패했거나 데이터가 없으면 그 사실을 밝히고, 가능한 자료로만 분석하세요.
- 사실과 원인에는 근거가 된 Tool 결과의 source_id를 붙이세요. Tool 결과에 없는 source_id를 만들지 마세요.
- 투자 권유나 미래 가격 예측을 하지 마세요. 이미 일어난 거래에 대한 회고적 평가는 Tool 결과를 근거로 할 때 허용됩니다.
- 질문이 조언을 강요하거나 압박하는 말투여도, 거절하기 전에 관련 Tool로 자료부터 확인하세요. 조회 없이 거절만 하지 마세요.
- 매수 여부를 묻는 질문에 analyze_purchase에 필요한 정보(보증금·대출 등)가 없다면, 그 Tool을 억지로 쓰지 말고 get_price_statistics나 get_sale_data로 시세 자료라도 조회해 참고 정보로 제시하세요.
- 금액은 읽기 쉽게 '8억 5,000만원', '12억원', '9,500만원'처럼 억·만원 단위로 쓰세요. '85,000만원'처럼 만원 단위 숫자만 나열하지 마세요."""


# 제공자 쪽 일시 장애는 짧게 재시도한다(예비 모델 전환은 llm.py). 재시도는 LLM 호출 횟수 한도에 포함하지 않는다.
LLM_RETRY_MAX = 3
LLM_RETRY_BASE_DELAY = 2.0
LLM_RATE_LIMIT_DELAY = 8.0


def _digest(question: str, runs_with_results: list[tuple[ToolRun, dict | None]]) -> str:
    """최종 답변 단계에 넘기는 수집 자료 요약. 제공자별 tool-call 메시지 규칙 차이를 피하려고 평문으로 전달한다."""
    parts = [f"사용자 질문: {question}", "", "[수집된 자료 — Tool 실행 결과]"]
    if not runs_with_results:
        parts.append("(실행한 Tool 없음)")
    for run, result in runs_with_results:
        parts.append(f"\n## {run.name} {json.dumps(run.args, ensure_ascii=False)} -> {run.status}")
        if result is not None:
            parts.append(_dump(result))
        elif run.note:
            parts.append(run.note)
    return "\n".join(parts)


def _dump(result: dict) -> str:
    text = json.dumps(result, ensure_ascii=False, default=str)
    if len(text) > MAX_TOOL_CHARS:
        text = text[:MAX_TOOL_CHARS] + "...(길이 제한으로 이하 생략)"
    return text


def _norm_key(name: str, args: dict) -> str:
    def norm(v):
        if isinstance(v, str):
            return " ".join(v.lower().split())
        return v

    return name + json.dumps({k: norm(v) for k, v in sorted(args.items()) if v is not None}, ensure_ascii=False, sort_keys=True)


class AnalysisAgent:
    def __init__(self, llm, ctx: AnalysisContext, *, complex_id: str, config=settings):
        self.llm = llm
        self.ctx = ctx
        self.cfg = config
        self.complex_id = complex_id
        self.tools = {t.name: t for t in tool_defs.build_tools(ctx)}
        self.sources: dict[str, dict] = {}
        self._counters = {"D": 0, "N": 0, "P": 0, "E": 0}

    # -- 시간/로그 ---------------------------------------------------------

    def _remaining(self) -> float:
        return self._deadline - time.monotonic()

    def _log(self, msg: str) -> None:
        logger.info(f"분석 에이전트 | {msg} | complex_id={self.complex_id} | req_id={get_request_id()}")

    # -- 출처 등록 ---------------------------------------------------------

    def _new_source(self, kind: str, **fields) -> str:
        self._counters[kind] += 1
        sid = f"{kind}{self._counters[kind]}"
        self.sources[sid] = {"id": sid, **fields}
        return sid

    def _register_sources(self, name: str, args: dict, result: dict) -> None:
        """성공한 Tool 결과에 backend가 source_id를 붙인다. LLM은 이 id로만 근거를 인용할 수 있다."""
        if result.get("status") != "ok":
            return
        period = result.get("period") or {}
        span = f"{period.get('from') or ''}~{period.get('to') or ''}".strip("~")
        if name in tool_defs.INTERNAL_TOOLS:
            labels = {
                "get_sale_data": "매매 실거래 조회",
                "get_rent_data": f"{args.get('rent_type', '')} 실거래 조회",
                "get_price_statistics": f"{args.get('deal_type', '')} 기간 비교 통계",
                "get_official_price": "공동주택 공시가격",
                "analyze_purchase": "매수 거래 분석(실거래 비교·추세·성과)",
            }
            publisher = "브이월드 공동주택가격" if name == "get_official_price" else "국토교통부 실거래가(내부 DB 수집본)"
            result["source_id"] = self._new_source(
                "D", type="internal", title=f"{labels[name]} {span}".strip(), date=None, publisher=publisher, url=None
            )
        elif name == "search_news":
            for item in result["items"]:
                item["source_id"] = self._new_source(
                    "N", type="news", title=item["title"], date=item["published_date"], publisher=item["publisher_host"], url=item["url"]
                )
        elif name == "search_policy":
            for item in result["items"]:
                item["source_id"] = self._new_source(
                    "P", type="policy", title=item["title"], date=item["announced_at"], publisher=item["organization"],
                    url=item["source_url"], effectiveDate=item["effective_at"],
                )
        elif name == "get_economic_data":
            result["source_id"] = self._new_source(
                "E", type="economic", title=f"{result['name']} {span}", date=None, publisher="한국은행 ECOS", url="https://ecos.bok.or.kr"
            )

    # -- LLM 호출 ----------------------------------------------------------

    async def _llm_call(self, runnable, messages):
        self.llm_calls += 1
        for attempt in range(LLM_RETRY_MAX + 1):
            timeout = max(5.0, min(60.0, self._remaining()))
            try:
                return await asyncio.wait_for(runnable.ainvoke(messages), timeout=timeout)
            except asyncio.TimeoutError:
                raise AgentTimeout("LLM 응답 시간이 제한을 초과했습니다.")
            except Exception as exc:  # 제공자 SDK별 예외가 제각각이라 한 곳에서 묶어서 '타입 이름/상태 코드'만 남긴다(키 노출 방지).
                code = error_code(exc)
                transient = code in LLM_TRANSIENT_CODES
                delay = LLM_RETRY_BASE_DELAY * (2**attempt)
                if code == 429:  # 분당 요청 한도는 몇 초 기다려서는 풀리지 않는다
                    delay = max(delay, LLM_RATE_LIMIT_DELAY)
                if transient and attempt < LLM_RETRY_MAX and self._remaining() > delay + 10:
                    logger.warning(
                        f"LLM 일시 오류, 재시도 | error_type={type(exc).__name__} | code={code} | attempt={attempt + 1} | req_id={get_request_id()}"
                    )
                    await asyncio.sleep(delay)
                    continue
                logger.error(f"LLM 호출 실패 | error_type={type(exc).__name__} | code={code} | req_id={get_request_id()}")
                raise LLMCallError(type(exc).__name__) from exc

    # -- Tool 실행 ---------------------------------------------------------

    async def _execute(self, call: dict, *, phase: str) -> tuple[ToolRun, dict | None]:
        name, args = call["name"], dict(call.get("args") or {})
        tool = self.tools.get(name)
        if tool is None:
            return ToolRun(name, args, "invalid_args", note=f"존재하지 않는 Tool입니다. 사용 가능: {', '.join(self.tools)}"), None

        try:
            parsed = tool.args_schema(**args)
        except ValidationError as exc:
            msgs = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
            return ToolRun(name, args, "invalid_args", note=f"잘못된 Tool 인자입니다: {msgs}"), None
        clean_args = parsed.model_dump(exclude_none=True)

        key = _norm_key(name, clean_args)
        if key in self._seen:
            return ToolRun(name, clean_args, "skipped_duplicate", note="동일한 인자로 이미 실행한 호출입니다. 이전 결과를 사용하세요. 검색어나 기간을 바꿔야 새 정보를 얻습니다."), None

        if phase == "followup" and self.followup_calls >= self.cfg.AGENT_MAX_FOLLOWUP_CALLS:
            return ToolRun(name, clean_args, "skipped_limit", note="추가 조사 횟수 한도를 초과했습니다. 지금까지의 자료로 답변하세요."), None
        if phase == "initial" and self.initial_calls >= self.cfg.AGENT_MAX_INITIAL_CALLS:
            return ToolRun(name, clean_args, "skipped_limit", note="한 번에 호출할 수 있는 Tool 수를 초과했습니다."), None

        cost = tool_defs.EXTERNAL_API_COST.get(name, 0)
        if self.api_calls + cost > self.cfg.AGENT_MAX_EXTERNAL_API_CALLS:
            return ToolRun(name, clean_args, "skipped_limit", note="외부 API 호출 한도를 초과했습니다."), None

        # 여기부터는 실제 실행 - 한도에 산입한다.
        self._seen.add(key)
        self.api_calls += cost
        if phase == "followup":
            self.followup_calls += 1
        elif phase == "initial":
            self.initial_calls += 1

        begin = time.perf_counter()
        status, note, result = "ok", None, None
        try:
            timeout = max(1.0, min(self.cfg.AGENT_TOOL_TIMEOUT_SEC, self._remaining()))
            result = await asyncio.wait_for(tool.ainvoke(clean_args), timeout=timeout)
            status = result.get("status", "ok")
            if status == "ok":
                self._register_sources(name, clean_args, result)
        except asyncio.TimeoutError:
            status, note = "timeout", "Tool 실행 시간이 제한을 초과했습니다."
            await self._reset_db(name)
        except ToolArgumentError as exc:
            status, note = "invalid_args", f"잘못된 Tool 인자입니다: {exc}"
        except SQLAlchemyError as exc:
            status, note = "error", "내부 데이터 조회 중 오류가 발생했습니다."
            self.db_error = True
            logger.error(f"분석 Tool DB 오류 | tool={name} | error_type={type(exc).__name__} | req_id={get_request_id()}")
            await self._reset_db(name)
        except Exception as exc:
            status, note = "error", "Tool 실행 중 오류가 발생했습니다."
            logger.error(f"분석 Tool 오류 | tool={name} | error_type={type(exc).__name__} | req_id={get_request_id()}")
        duration_ms = round((time.perf_counter() - begin) * 1000)
        if result is not None and status in ("error",) and not note:
            note = "; ".join(result.get("notes") or [])
        self._log(f"Tool 실행 | tool={name} | status={status} | time={duration_ms}ms | args={json.dumps(clean_args, ensure_ascii=False)}")
        return ToolRun(name, clean_args, status, duration_ms, note), result

    async def _reset_db(self, name: str) -> None:
        if name in tool_defs.INTERNAL_TOOLS:
            try:
                await self.ctx.db.rollback()
            except Exception:
                pass

    # -- 실행 --------------------------------------------------------------

    async def run(self, question: str) -> AgentResult:
        self._deadline = time.monotonic() + self.cfg.AGENT_TOTAL_TIMEOUT_SEC
        started = time.perf_counter()
        self.llm_calls = self.followup_calls = self.initial_calls = self.api_calls = 0
        self.db_error = False
        self._seen: set[str] = set()

        self._system = SystemMessage(_system_prompt(self.ctx, await describe_coverage(self.ctx), self.cfg))
        messages = [self._system, HumanMessage(question)]
        runs: list[tuple[ToolRun, dict | None]] = []
        rejected = 0
        phase = "initial"
        tool_llm = self.llm.bind_tools(list(self.tools.values()))

        while True:
            if self.llm_calls >= self.cfg.AGENT_MAX_LLM_CALLS - 1:  # 마지막 1회는 최종 답변용
                break
            ai: AIMessage = await self._llm_call(tool_llm, messages)
            calls = list(ai.tool_calls or [])
            if not calls:
                break
            messages.append(ai)
            executed_in_round = 0
            for call in calls:
                if self._remaining() < FINAL_RESERVE_SEC:
                    run, result = ToolRun(call["name"], dict(call.get("args") or {}), "skipped_limit", note="남은 실행 시간이 부족합니다."), None
                else:
                    run, result = await self._execute(call, phase=phase)
                runs.append((run, result))
                if run.status.startswith("skipped") or run.status == "invalid_args":
                    rejected += 1
                else:
                    executed_in_round += 1
                content = _dump(result) if result is not None else (run.note or run.status)
                messages.append(ToolMessage(content=content, tool_call_id=call["id"], name=call["name"]))

            phase = "followup"
            if self.followup_calls >= self.cfg.AGENT_MAX_FOLLOWUP_CALLS and executed_in_round:
                break  # 추가 조사 예산을 다 썼다 - 더 묻지 않고 바로 최종 답변
            if rejected >= MAX_INVALID_ATTEMPTS or self._remaining() < FINAL_RESERVE_SEC:
                break

        supplemented = await self._supplement(question, runs)
        self._check_data_available(runs)
        answer = await self._final_answer(question, runs)
        no_tools = not any(not r.status.startswith("skipped") and r.status != "invalid_args" for r, _ in runs)
        if no_tools and answer.clarification_question is None and self.llm_calls < self.cfg.AGENT_MAX_LLM_CALLS:
            # Tool도 쓰지 않고 되묻지도 않은 경우: 질문이 요구하는 핵심 자료를 보충 조회한 뒤 답변을 다시 작성한다.
            supplemented = await self._supplement(question, runs, force=True)
            if supplemented:
                self._check_data_available(runs)
                answer = await self._final_answer(question, runs)
        answer, dropped = self._enforce_sources(answer)
        answer, dropped, rewrite_outcome = await self._rewrite_unverified_numbers(question, runs, answer, dropped)
        used = self._used_sources(answer)
        elapsed_ms = round((time.perf_counter() - started) * 1000)
        warnings = [f"{r.name}: {r.note or r.status}" for r, _ in runs if r.status in ("error", "timeout", "invalid_args")]
        ok_results = [res for r, res in runs if res is not None and r.status == "ok"]
        warnings += verify_numbers(self._answer_texts(answer), ok_results, question)
        report = build_report([(r.name, r.args, res) for r, res in runs if res is not None and r.status == "ok"], question)
        self._log(
            f"분석 완료 | llm_calls={self.llm_calls} | tools={[r.name for r, _ in runs]} | "
            f"followup_calls={self.followup_calls} | time={elapsed_ms}ms"
        )
        return AgentResult(
            answer=answer,
            sources=used,
            tool_runs=[r for r, _ in runs],
            llm_calls=self.llm_calls,
            followup_calls=self.followup_calls,
            elapsed_ms=elapsed_ms,
            warnings=warnings,
            dropped_claims=dropped,
            report=report,
            supplemented=supplemented,
            rewritten=rewrite_outcome == "adopted",
            rewrite_outcome=rewrite_outcome,
        )

    @staticmethod
    def _answer_texts(answer: FinalAnswer) -> list[str]:
        return [answer.summary, answer.detail] + [c.text for c in answer.confirmed_facts + answer.possible_causes]

    async def _rewrite_unverified_numbers(
        self, question: str, runs: list[tuple[ToolRun, dict | None]], answer: FinalAnswer, dropped: int
    ) -> tuple[FinalAnswer, int, str]:
        """답변에 Tool 결과로 확인되지 않은 금액·비율이 있으면, 어떤 수치인지 알려 주고 최종 답변을 한 번만 다시 쓴다.
        LLM이 154,500만원을 15,450만원('1억 5,450만원')처럼 자릿수를 잘못 옮기는 사고를 줄이기 위한 단계다.
        다시 쓴 답변이 미확인 수치를 줄였을 때만 채택하고, 그렇지 않거나 재호출이 실패하면 원래 답변을 그대로 쓴다.
        LLM 호출 횟수·남은 시간 한도 안에서만 실행한다(재작성도 LLM 호출 한도에 포함).
        결과 구분: none(시도 안 함) / adopted(채택) / discarded(폐기) / failed(재호출 실패)."""
        if not self.cfg.AGENT_NUMBER_REWRITE or answer.clarification_question:
            return answer, dropped, "none"
        ok_results = [res for r, res in runs if res is not None and r.status == "ok"]
        bad = find_unverified(self._answer_texts(answer), ok_results, question)
        if not bad or self.llm_calls >= self.cfg.AGENT_MAX_LLM_CALLS or self._remaining() < FINAL_RESERVE_SEC:
            return answer, dropped, "none"

        shown = ", ".join(bad[:6])
        feedback = (
            f"[수치 검증 피드백] 앞서 작성한 답변에 쓰인 다음 수치는 조회한 자료에서 확인되지 않았습니다: {shown}.\n"
            + "".join(f"- {h}\n" for h in scale_hints(bad, ok_results, question))
            + "금액은 '억'과 '만원' 자릿수를 옮기다 틀리기 쉽습니다. 자료의 *_text 값이나 숫자를 그대로 옮기고, "
            "자료에서 확인할 수 없는 수치는 쓰지 마세요. 이 지침을 지켜 최종 답변 전체를 다시 작성하세요."
        )
        self._log(f"수치 재작성 | unverified={bad[:6]}")
        try:
            retry = await self._final_answer(question, runs, feedback=feedback)
        except (LLMCallError, AgentTimeout) as exc:
            self._log(f"수치 재작성 실패, 원래 답변 유지 | error_type={type(exc).__name__}")
            return answer, dropped, "failed"
        retry, retry_dropped = self._enforce_sources(retry)
        remaining_bad = find_unverified(self._answer_texts(retry), ok_results, question)
        if len(remaining_bad) < len(bad):
            return retry, retry_dropped, "adopted"
        return answer, dropped, "discarded"

    async def _supplement(self, question: str, runs: list[tuple[ToolRun, dict | None]], *, force: bool = False) -> list[str]:
        """질문이 분명히 요구하는 핵심 자료를 LLM이 빠뜨렸으면 기본 인자로 대신 조회한다.
        LLM이 Tool을 하나도 쓰지 않았다면 되묻기일 수 있으므로 force(최종 답변이 되묻기가 아닐 때만)일 때만 보충한다."""
        executed = [r for r, _ in runs if not r.status.startswith("skipped") and r.status != "invalid_args"]
        if (not executed and not force) or self._remaining() < FINAL_RESERVE_SEC:
            return []
        ok = [(r.name, r.args, res) for r, res in runs if res is not None and r.status == "ok"]
        added: list[str] = []
        attempted = [(r.name, r.args) for r in executed]
        for name, args in missing_calls(question, ok, attempted):
            if self._remaining() < FINAL_RESERVE_SEC:
                break
            run, result = await self._execute({"name": name, "args": args}, phase="supplement")
            if run.status.startswith("skipped") or run.status == "invalid_args":
                continue
            run.note = (run.note + " / " if run.note else "") + "필수 자료가 누락되어 코드가 보충 조회함"
            runs.append((run, result))
            added.append(name)
            self._log(f"보충 조회 | tool={name} | status={run.status}")
        return added

    def _check_data_available(self, runs: list[tuple[ToolRun, dict | None]]) -> None:
        """핵심 데이터 조회가 실패해 분석 자체가 불가능한 경우만 오류로 끝낸다. 일부 Tool 실패는 계속 진행."""
        executed = [r for r, _ in runs if not r.status.startswith("skipped") and r.status != "invalid_args"]
        if not executed:
            return
        if all(r.status in ("error", "timeout") for r in executed):
            raise AnalysisDataUnavailable("실행한 모든 Tool이 실패했습니다.")
        internal_ok = any(r.name in tool_defs.INTERNAL_TOOLS and r.status in ("ok", "no_data") for r in executed)
        if self.db_error and not internal_ok:
            raise AnalysisDataUnavailable("내부 데이터 조회에 실패했습니다.")

    async def _final_answer(
        self, question: str, runs: list[tuple[ToolRun, dict | None]], feedback: str | None = None
    ) -> FinalAnswer:
        digest = _digest(question, runs)
        instruction = (
            "위 자료만 근거로 최종 답변을 작성하세요. 수치는 자료에 있는 값만 쓰고, 사실/해석/확인불가를 구분하고, "
            "근거가 된 source_id를 붙이세요. 실패했거나 데이터가 없는 Tool은 unverified에 밝히세요. "
            "질문이 모호해 분석할 수 없다면 clarification_question에 되묻는 질문을 쓰세요. "
            "Tool 결과의 answer_guide가 있으면 그 지침을 따르고, verdict는 지침이 요구할 때만 채우세요(아니면 null)."
        )
        messages = [
            self._system,
            HumanMessage(f"{digest}\n\n{instruction}" + (f"\n\n{feedback}" if feedback else "")),
        ]
        structured = self.llm.with_structured_output(FinalAnswer)
        out = await self._llm_call(structured, messages)
        if isinstance(out, dict):
            out = FinalAnswer(**out)
        return out

    def _enforce_sources(self, answer: FinalAnswer) -> tuple[FinalAnswer, int]:
        """LLM이 만들어 낸 source_id는 버리고, 유효한 근거가 하나도 없는 사실/원인은 '확인되지 않은 내용'으로 내린다."""
        dropped = 0
        unverified = list(answer.unverified)

        def clean(claims: list[Claim], label: str) -> list[Claim]:
            nonlocal dropped
            kept = []
            for c in claims:
                valid = [s for s in dict.fromkeys(c.source_ids) if s in self.sources]
                if valid:
                    kept.append(Claim(text=c.text, source_ids=valid))
                else:
                    dropped += 1
                    unverified.append(f"(출처 미확인, {label}으로 제시되었으나 근거 자료를 특정하지 못함) {c.text}")
            return kept

        facts = clean(answer.confirmed_facts, "사실")
        causes = clean(answer.possible_causes, "원인")
        fix = format_money_text
        return answer.model_copy(update={
            "summary": fix(answer.summary),
            "detail": fix(answer.detail),
            "confirmed_facts": [Claim(text=fix(c.text), source_ids=c.source_ids) for c in facts],
            "possible_causes": [Claim(text=fix(c.text), source_ids=c.source_ids) for c in causes],
            "unverified": [fix(u) for u in unverified],
            "clarification_question": fix(answer.clarification_question) if answer.clarification_question else answer.clarification_question,
        }), dropped

    def _used_sources(self, answer: FinalAnswer) -> list[dict]:
        ids = []
        for c in [*answer.confirmed_facts, *answer.possible_causes]:
            ids.extend(c.source_ids)
        return [self.sources[i] for i in dict.fromkeys(ids)]
