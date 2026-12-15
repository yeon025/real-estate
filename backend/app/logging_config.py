import contextvars
import logging
import sys
from urllib.parse import parse_qsl, urlencode

_request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

# 쿼리스트링에 이 이름(대소문자 무시, 전체 일치)으로 들어오면 값을 가린다.
# 예: 구글 OAuth 콜백의 code/state (토큰 교환에 쓰일 수 있는 1회용 비밀값).
_SENSITIVE_QUERY_KEYS = {
    "code",
    "state",
    "token",
    "secret",
    "password",
    "key",
    "access_token",
    "refresh_token",
    "id_token",
    "client_secret",
    "api_key",
}


def _mask_value(value: str) -> str:
    if len(value) <= 10:
        return "*" * len(value)
    return f"{value[:4]}...{value[-4:]}"


def build_logged_path(path: str, query: str) -> str:
    """로그에 남길 경로를 만든다. 민감한 쿼리 파라미터 값은 마스킹한다."""
    if not query:
        return path
    masked_pairs = [
        (key, _mask_value(value) if key.lower() in _SENSITIVE_QUERY_KEYS else value)
        for key, value in parse_qsl(query, keep_blank_values=True)
    ]
    return f"{path}?{urlencode(masked_pairs)}"


def set_request_id(request_id: str) -> contextvars.Token:
    return _request_id_var.set(request_id)


def reset_request_id(token: contextvars.Token) -> None:
    _request_id_var.reset(token)


def get_request_id() -> str:
    return _request_id_var.get()


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(levelname)s: [%(filename)s:%(lineno)d] %(message)s"))

    logger = logging.getLogger("app")
    logger.setLevel(level)
    logger.handlers.clear()
    logger.addHandler(handler)
    logger.propagate = False
