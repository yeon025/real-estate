import httpx

from app.config import settings
from app.logging_util import log_api_call

BASE_URL = "https://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade"
TITLE = "국토교통부 아파트 매매 실거래가"


async def get_apartment_sales(lawd_cd: str, deal_ymd: str, page_no: int = 1, num_of_rows: int = 10) -> dict:
    """RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade 호출 (실제 호출로 검증 완료, resultCode 000 확인됨).
    serviceKey는 공공데이터포털에서 받은 '인코딩된' 키를 그대로 쿼리스트링에 이어붙여야 한다
    (httpx params=에 넣으면 %가 재인코딩되어 인증이 깨짐).
    """
    params_for_log = {
        "serviceKey": settings.MOLIT_SERVICE_KEY,
        "LAWD_CD": lawd_cd,
        "DEAL_YMD": deal_ymd,
        "pageNo": page_no,
        "numOfRows": num_of_rows,
    }
    query = (
        f"serviceKey={settings.MOLIT_SERVICE_KEY}"
        f"&LAWD_CD={lawd_cd}"
        f"&DEAL_YMD={deal_ymd}"
        f"&pageNo={page_no}"
        f"&numOfRows={num_of_rows}"
    )
    url = f"{BASE_URL}?{query}"

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(url)
    except httpx.RequestError as exc:
        log_api_call(TITLE, url, params_for_log, error=f"연결/타임아웃 오류: {exc!r}")
        return {"ok": False, "error": "connection_error", "detail": str(exc)}

    parsed_json = None
    try:
        parsed_json = response.json()
    except ValueError:
        parsed_json = None

    log_api_call(
        TITLE,
        url,
        params_for_log,
        status_code=response.status_code,
        parsed_json=parsed_json,
        raw_text=response.text,
    )

    return {
        "ok": response.status_code == 200,
        "status_code": response.status_code,
        "content_type": response.headers.get("content-type"),
        "json": parsed_json,
        "raw": response.text,
    }
