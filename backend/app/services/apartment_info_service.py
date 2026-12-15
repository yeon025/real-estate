import time

import httpx

from app.config import settings
from app.logging_util import log_api_call

BASE_URL = "https://apis.data.go.kr/1613000/AptBasisInfoServiceV5"
TITLE = "국토교통부 공동주택 기본 정보제공 서비스 (기본 정보조회)"

# 실제 호출로 검증 완료 (resultCode 00, NORMAL SERVICE.): 공동주택 기본 정보조회 -
# getAphusBassInfoV5 - 요청변수: serviceKey(소문자 s), kaptCode.
# (공동주택 상세 정보조회 getAphusDtlInfoV5는 받아온 필드를 쓰는 곳이 없어서 제거했다 -
# 주차대수/승강기수/복지시설 등을 보여줄 계획이 생기면 그때 다시 추가할 것.)
BASIC_INFO_PATH = "getAphusBassInfoV5"


async def get_apartment_info(kapt_code: str) -> dict:
    query = f"serviceKey={settings.MOLIT_SERVICE_KEY}&kaptCode={kapt_code}"
    url = f"{BASE_URL}/{BASIC_INFO_PATH}?{query}"

    start = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(url)
    except httpx.RequestError as exc:
        duration_ms = round((time.perf_counter() - start) * 1000)
        log_api_call(TITLE, duration_ms=duration_ms, error=exc)
        return {"ok": False, "error": "connection_error", "detail": str(exc)}
    duration_ms = round((time.perf_counter() - start) * 1000)

    parsed_json = None
    try:
        parsed_json = response.json()
    except ValueError:
        parsed_json = None

    log_api_call(TITLE, status_code=response.status_code, duration_ms=duration_ms)

    return {
        "ok": response.status_code == 200,
        "status_code": response.status_code,
        "content_type": response.headers.get("content-type"),
        "json": parsed_json,
        "raw": response.text,
    }
