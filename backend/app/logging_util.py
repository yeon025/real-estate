import logging

from app.logging_config import get_request_id

logger = logging.getLogger("app")


def log_api_call(
    title: str,
    status_code: int | None = None,
    duration_ms: int | None = None,
    error: BaseException | str | None = None,
) -> None:
    req_id = get_request_id()

    if error is not None:
        if isinstance(error, BaseException):
            error_type = type(error).__name__
            error_msg = str(error)
        else:
            error_type, error_msg = "Error", str(error)
        parts = [f"req_id={req_id}", f"error_type={error_type}", f'error_msg="{error_msg}"']
        logger.error(f"외부 API 호출 실패: {title} | " + " | ".join(parts), stacklevel=2)
        return

    parts = []
    if status_code is not None:
        parts.append(f"status={status_code}")
    if duration_ms is not None:
        parts.append(f"time={duration_ms}ms")
    parts.append(f"req_id={req_id}")
    logger.info(f"외부 API 호출 완료: {title} | " + " | ".join(parts), stacklevel=2)
