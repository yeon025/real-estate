"""API 에러 응답(`{"detail": {"code", "message"}}`)을 라우터마다 새로 쓰지 않도록 모아둔 곳.
문구가 여러 라우터에 중복되면(예: COMPLEX_NOT_FOUND가 5곳) 한쪽만 고치고 나머지를 놓치기 쉽다."""

from fastapi import HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


def _error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code, detail={"code": code, "message": message})


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """요청 바디/쿼리 검증 실패(FastAPI 기본은 `{"detail": [...]}` 배열)도 다른 에러와 같은 모양으로 맞춘다."""
    first = exc.errors()[0]
    loc = ".".join(str(p) for p in first["loc"] if p != "body")
    msg = first["msg"].removeprefix("Value error, ")
    message = f"{loc}: {msg}" if loc else msg
    return JSONResponse(
        {"detail": {"code": "VALIDATION_ERROR", "message": message}}, status_code=status.HTTP_422_UNPROCESSABLE_CONTENT
    )


# ---------- 인증 ----------

def no_token() -> HTTPException:
    return _error(status.HTTP_401_UNAUTHORIZED, "NO_TOKEN", "인증이 필요합니다.")


def invalid_token() -> HTTPException:
    return _error(status.HTTP_401_UNAUTHORIZED, "INVALID_TOKEN", "유효하지 않은 토큰입니다.")


def user_not_found() -> HTTPException:
    return _error(status.HTTP_401_UNAUTHORIZED, "USER_NOT_FOUND", "사용자를 찾을 수 없습니다.")


def admin_only() -> HTTPException:
    return _error(status.HTTP_403_FORBIDDEN, "ADMIN_ONLY", "관리자 권한이 필요합니다.")


def google_oauth_not_configured() -> HTTPException:
    return _error(status.HTTP_503_SERVICE_UNAVAILABLE, "GOOGLE_OAUTH_NOT_CONFIGURED", "GOOGLE_CLIENT_ID가 설정되지 않았습니다.")


def google_auth_failed(reason: str) -> HTTPException:
    return _error(status.HTTP_401_UNAUTHORIZED, "GOOGLE_AUTH_FAILED", reason)


# ---------- 단지 / 즐겨찾기 / 공시가격 ----------

def complex_not_found() -> HTTPException:
    return _error(status.HTTP_404_NOT_FOUND, "COMPLEX_NOT_FOUND", "단지를 찾을 수 없습니다.")


def complex_not_favorited() -> HTTPException:
    return _error(
        status.HTTP_404_NOT_FOUND, "COMPLEX_NOT_FAVORITED", "즐겨찾기에 추가된 단지만 선호 동·호를 저장할 수 있습니다."
    )


def pnu_unavailable() -> HTTPException:
    return _error(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "PNU_UNAVAILABLE",
        "이 단지는 주소 정보가 없어 공시가격을 조회할 수 없습니다. 관리자에게 단지 기본정보 수집을 요청하세요.",
    )


def official_price_api_error() -> HTTPException:
    return _error(status.HTTP_502_BAD_GATEWAY, "OFFICIAL_PRICE_API_ERROR", "공시가격 조회에 실패했습니다.")


# ---------- AI 분석 ----------

def llm_not_configured(reason: str) -> HTTPException:
    return _error(status.HTTP_503_SERVICE_UNAVAILABLE, "LLM_NOT_CONFIGURED", f"AI 분석을 사용할 수 없습니다. {reason}")


def analysis_timeout() -> HTTPException:
    return _error(
        status.HTTP_504_GATEWAY_TIMEOUT,
        "ANALYSIS_TIMEOUT",
        "분석 시간이 제한을 초과했습니다. 질문을 더 구체적으로 해서 다시 시도해주세요.",
    )


def llm_error() -> HTTPException:
    return _error(status.HTTP_502_BAD_GATEWAY, "LLM_ERROR", "AI 모델 호출에 실패했습니다. 잠시 후 다시 시도해주세요.")


def analysis_data_unavailable() -> HTTPException:
    return _error(
        status.HTTP_502_BAD_GATEWAY, "ANALYSIS_DATA_UNAVAILABLE", "분석에 필요한 데이터를 조회하지 못했습니다. 잠시 후 다시 시도해주세요."
    )


def guest_rate_limited(message: str) -> HTTPException:
    return _error(status.HTTP_429_TOO_MANY_REQUESTS, "GUEST_RATE_LIMITED", message)


# ---------- 관리자 — 데이터 수집 ----------

def job_not_found() -> HTTPException:
    return _error(status.HTTP_404_NOT_FOUND, "JOB_NOT_FOUND", "작업을 찾을 수 없습니다.")


def invalid_kind(message: str) -> HTTPException:
    return _error(status.HTTP_400_BAD_REQUEST, "INVALID_KIND", message)


def apply_failed(message: str) -> HTTPException:
    return _error(status.HTTP_409_CONFLICT, "APPLY_FAILED", message)


def cleanup_blocked(message: str) -> HTTPException:
    return _error(status.HTTP_400_BAD_REQUEST, "CLEANUP_BLOCKED", message)
