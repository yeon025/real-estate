"""실제 국토교통부/브이월드 API를 호출하는 테스트. 기본 실행에서는 제외된다
("pytest.ini"의 addopts). 명시적으로 돌리려면:

    pytest -m real_api

.env에 유효한 MOLIT_SERVICE_KEY/VWORLD_API_KEY가 있어야 하고, 네트워크가 필요하다.
"""

import pytest

from app.collection import pipeline
from app.services import official_price_service

pytestmark = pytest.mark.real_api


async def test_call_sale_against_real_api(db_session):
    job = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "11680", "deal_ymd": "202409"})
    assert job.http_status == 200
    assert job.state == "previewed"
    assert job.requested_count and job.requested_count > 0
    assert len(job.parsed_items) > 0


async def test_call_rent_against_real_api(db_session):
    job = await pipeline.call(db_session, kind="rent", params={"lawd_cd": "11680", "deal_ymd": "202409"})
    assert job.http_status == 200
    assert job.state == "previewed"
    assert len(job.parsed_items) > 0


async def test_call_complex_list_against_real_api(db_session):
    job = await pipeline.call(db_session, kind="complex_list", params={"sigungu_code": "11680"})
    assert job.http_status == 200
    assert job.state == "previewed"
    assert len(job.parsed_items) > 0
    assert all(item["kapt_code"].startswith("A") for item in job.parsed_items)


async def test_call_complex_info_against_real_api(db_session):
    job = await pipeline.call(db_session, kind="complex_info", params={"kapt_code": "A10027875", "detail": False})
    assert job.http_status == 200
    assert job.state == "previewed"
    assert job.parsed_items[0]["kapt_code"] == "A10027875"


async def test_full_call_then_apply_against_real_sale_api(db_session):
    """call -> apply 전체 흐름을 진짜 API 응답으로 한 번 더 확인 (모킹 테스트와 별개로).
    이 DB에 이미 같은 거래가 수집돼 있을 수도 있으므로(수동 점검 등) insert/update 비율은
    가정하지 않고, "파싱된 건수만큼 반드시 처리된다"는 것만 확인한다."""
    job = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "11680", "deal_ymd": "202409", "num_of_rows": 5})
    applied = await pipeline.apply(db_session, job_id=job.id)
    assert applied.state in ("success", "warning")
    assert applied.added_count + applied.updated_count == len(job.parsed_items)


async def test_vworld_official_price_against_real_api():
    """브이월드 공시가격 API는 한동안 domain 파라미터를 보내지 않아 INCORRECT_KEY만 반환했었다
    (키 자체는 유효했음). domain(VWORLD_DOMAIN)을 추가하고 나서 실제 데이터가 반환되는 것을
    확인했다 - 이 테스트가 실패하면 domain 설정이나 키 상태를 다시 확인할 것."""
    result = await official_price_service.get_official_price(pnu="1165010100104240028")
    body = result.get("json") or {}
    prices = body.get("apartHousingPrices") or {}
    assert prices.get("resultCode") not in ("INCORRECT_KEY", "PARAM_REQUIRED")
    assert len(prices.get("field") or []) > 0


async def test_fetch_price_items_pages_a_large_complex_against_real_api():
    """고덕아르테온(PNU 1174010300105190000)은 연도당 공시가격 레코드가 1000건을 넘어
    여러 페이지를 받아야 한다 - 동시 페이지 호출로 끝까지 모이는지 실제 API로 확인한다."""
    items = await official_price_service.fetch_price_items("1174010300105190000", std_year="2024")
    assert items is not None
    assert len(items) > 1000


async def test_molit_press_release_board_against_real_site():
    """국토교통부 보도자료 게시판 실제 조회(HTML 구조 변경 감지용). 네트워크 필요."""
    from app.services import molit_press_service as molit

    async with molit.MolitSession() as session:
        listing = await session.search_list(None, "2025-10-01", "2025-10-31", "주택토지")
        assert listing["ok"] and listing["items"], listing
        detail = await session.fetch_detail(listing["items"][0]["id"])
        assert detail["ok"] and detail["title"] and detail["registered_at"]


async def test_policy_news_api_against_real_service():
    """정책브리핑 정책뉴스 API 실제 조회(경로/제약 변경 감지용). MOLIT_SERVICE_KEY에 해당 API 활용신청이 승인되어 있어야 한다."""
    from datetime import date, timedelta

    from app.services import policy_news_service as pn

    end = date.today() - timedelta(days=1)
    result = await pn.fetch_range(end - timedelta(days=5), end)
    assert result["ok"] and result["items"] and not result["failed_windows"], result
    first = result["items"][0]
    assert first["title"] and first["body"] and first["approved"] and first["url"].startswith("https://www.korea.kr/")
