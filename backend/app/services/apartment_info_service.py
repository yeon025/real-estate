import time

import httpx

from app.config import settings
from app.logging_util import log_api_call

BASE_URL = "https://apis.data.go.kr/1613000/AptBasisInfoServiceV5"
TITLE = "국토교통부 공동주택 기본 정보제공 서비스"

# 실제 호출로 검증 완료 (resultCode 00, NORMAL SERVICE.):
#   1) 공동주택 기본 정보조회 - getAphusBassInfoV5 - 요청변수: serviceKey(소문자 s), kaptCode
#   2) 공동주택 상세 정보조회 - getAphusDtlInfoV5  - 요청변수: ServiceKey(대문자 S), kaptCode
BASIC_INFO_PATH = "getAphusBassInfoV5"
DETAIL_INFO_PATH = "getAphusDtlInfoV5"


async def get_apartment_info(kapt_code: str, detail: bool = False) -> dict:
    if detail:
        operation = DETAIL_INFO_PATH
        key_param_name = "ServiceKey"
        title = f"{TITLE} (상세 정보조회)"
    else:
        operation = BASIC_INFO_PATH
        key_param_name = "serviceKey"
        title = f"{TITLE} (기본 정보조회)"

    query = f"{key_param_name}={settings.MOLIT_SERVICE_KEY}&kaptCode={kapt_code}"
    url = f"{BASE_URL}/{operation}?{query}"

    start = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(url)
    except httpx.RequestError as exc:
        duration_ms = round((time.perf_counter() - start) * 1000)
        log_api_call(title, duration_ms=duration_ms, error=exc)
        return {"ok": False, "error": "connection_error", "detail": str(exc)}
    duration_ms = round((time.perf_counter() - start) * 1000)

    parsed_json = None
    try:
        parsed_json = response.json()
    except ValueError:
        parsed_json = None

    log_api_call(title, status_code=response.status_code, duration_ms=duration_ms)

    return {
        "ok": response.status_code == 200,
        "status_code": response.status_code,
        "content_type": response.headers.get("content-type"),
        "json": parsed_json,
        "raw": response.text,
    }
