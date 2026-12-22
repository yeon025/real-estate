import logging
import time

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.agent import AgentTimeout, AnalysisAgent, AnalysisDataUnavailable, LLMCallError
from app.analysis.internal_data import AnalysisContext
from app.analysis.llm import LLMNotConfigured, build_llm
from app.auth.deps import get_current_user_optional
from app.auth.rate_limit import guest_analysis_rate_limit
from app.db.models import Complex, User
from app.db.session import get_db
from app.logging_config import get_request_id

router = APIRouter(prefix="/api", tags=["analysis"])
logger = logging.getLogger("app")


class AnalysisRequest(BaseModel):
    complexId: str = Field(min_length=1, max_length=32, description="단지 ID (complexes.kapt_code)", examples=["A10027875"])
    question: str = Field(min_length=2, max_length=500, examples=["2025년에 이 아파트 매매가격이 상승한 이유가 뭐야?"])

    @field_validator("question")
    @classmethod
    def _strip_question(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError("질문은 2자 이상이어야 합니다.")
        return v


def get_llm():
    """테스트에서 dependency_overrides로 가짜 LLM을 주입할 수 있게 별도 의존성으로 분리했다."""
    try:
        return build_llm()
    except LLMNotConfigured as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "LLM_NOT_CONFIGURED", "message": f"AI 분석을 사용할 수 없습니다. {exc}"},
        )


def _claim_out(c) -> dict:
    return {"text": c.text, "sourceIds": c.source_ids}


@router.post("/analysis", dependencies=[Depends(guest_analysis_rate_limit)])
async def analyze(
    body: AnalysisRequest,
    user: User | None = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db),
    llm=Depends(get_llm),
) -> dict:
    """자연어 질문 -> (LLM이 고른 Tool로 내부 DB/외부 자료 조회) -> 근거와 출처가 붙은 분석 결과.
    분석 결과와 외부 검색 결과는 어디에도 저장하지 않는다. 로그인 없이(게스트) 호출할 수도 있으며,
    그 경우 guest_analysis_rate_limit이 IP 기준으로 호출 빈도를 제한한다."""
    complex_row = await db.get(Complex, body.complexId)
    if complex_row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "COMPLEX_NOT_FOUND", "message": "단지를 찾을 수 없습니다."})

    user_id = user.id if user is not None else None
    logger.info(
        f"분석 요청 | complex_id={body.complexId} | question={body.question!r} "
        f"| user={user_id if user_id is not None else 'guest'} | req_id={get_request_id()}"
    )
    started = time.perf_counter()
    agent = AnalysisAgent(llm, AnalysisContext(db=db, complex=complex_row, user_id=user_id), complex_id=body.complexId)
    try:
        result = await agent.run(body.question)
    except AgentTimeout:
        logger.error(f"분석 시간 초과 | complex_id={body.complexId} | req_id={get_request_id()}")
        raise HTTPException(
            status.HTTP_504_GATEWAY_TIMEOUT,
            detail={"code": "ANALYSIS_TIMEOUT", "message": "분석 시간이 제한을 초과했습니다. 질문을 더 구체적으로 해서 다시 시도해주세요."},
        )
    except LLMCallError:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            detail={"code": "LLM_ERROR", "message": "AI 모델 호출에 실패했습니다. 잠시 후 다시 시도해주세요."},
        )
    except AnalysisDataUnavailable as exc:
        logger.error(f"분석 불가 | complex_id={body.complexId} | reason={exc} | req_id={get_request_id()}")
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            detail={"code": "ANALYSIS_DATA_UNAVAILABLE", "message": "분석에 필요한 데이터를 조회하지 못했습니다. 잠시 후 다시 시도해주세요."},
        )

    answer = result.answer
    total_ms = round((time.perf_counter() - started) * 1000)
    logger.info(f"분석 응답 | complex_id={body.complexId} | total_time={total_ms}ms | llm_calls={result.llm_calls} | req_id={get_request_id()}")
    return {
        "question": body.question,
        "complexId": complex_row.kapt_code,
        "complexName": complex_row.name,
        "summary": answer.summary,
        "detail": answer.detail,
        "confirmedFacts": [_claim_out(c) for c in answer.confirmed_facts],
        "possibleCauses": [_claim_out(c) for c in answer.possible_causes],
        "unverified": answer.unverified,
        "clarificationQuestion": answer.clarification_question,
        "verdict": answer.verdict,
        "report": result.report,
        "sources": result.sources,
        "toolsUsed": [
            {"name": r.name, "args": r.args, "status": r.status, "durationMs": r.duration_ms, "note": r.note}
            for r in result.tool_runs
        ],
        "meta": {
            "llmCalls": result.llm_calls,
            "toolCalls": sum(1 for r in result.tool_runs if not r.status.startswith("skipped") and r.status != "invalid_args"),
            "followupCalls": result.followup_calls,
            "elapsedMs": result.elapsed_ms,
            "warnings": result.warnings,
            "supplemented": result.supplemented,
        },
    }
