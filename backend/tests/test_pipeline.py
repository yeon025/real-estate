"""call()/apply() 파이프라인을 실제 DB(세이브포인트로 격리)에 대해 검증한다.
외부 API 호출은 실제 응답 샘플로 모킹한다 - 네트워크를 타지 않는다."""

import pytest
from sqlalchemy import func, select

from app.collection import pipeline
from app.collection.pipeline import PipelineError
from app.db.models import Apartment, CollectionJob, SaleTransaction
from app.services import apartment_sale_service, complex_service
from tests.conftest import make_complex

SALE_XML = """<?xml version="1.0" encoding="utf-8" standalone="yes"?><response><header><resultCode>000</resultCode><resultMsg>OK</resultMsg></header><body><items><item><aptNm>도곡렉슬</aptNm><buildYear>2006</buildYear><dealAmount>215,000</dealAmount><dealDay>28</dealDay><dealMonth>9</dealMonth><dealYear>2024</dealYear><dealingGbn>중개거래</dealingGbn><excluUseAr>59.9772</excluUseAr><floor>18</floor><jibun>527</jibun><sggCd>99999</sggCd><umdNm>도곡동</umdNm></item><item><aptNm>은마</aptNm><buildYear>1979</buildYear><dealAmount>262,500</dealAmount><dealDay>30</dealDay><dealMonth>9</dealMonth><dealYear>2024</dealYear><excluUseAr>76.79</excluUseAr><floor>4</floor><jibun>316</jibun><sggCd>99999</sggCd><umdNm>대치동</umdNm></item></items><numOfRows>2</numOfRows><pageNo>1</pageNo><totalCount>2</totalCount></body></response>"""


def _fake_ok_result(raw: str) -> dict:
    return {"ok": True, "status_code": 200, "content_type": "application/xml", "json": None, "raw": raw}


@pytest.fixture
def mock_sale_api(monkeypatch):
    async def _fake(lawd_cd, deal_ymd, page_no=1, num_of_rows=100):
        return _fake_ok_result(SALE_XML)

    monkeypatch.setattr(apartment_sale_service, "get_apartment_sales", _fake)


async def test_call_does_not_touch_sale_transactions(db_session, mock_sale_api):
    before = (await db_session.execute(select(func.count()).select_from(SaleTransaction))).scalar_one()

    job = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202409"})

    after = (await db_session.execute(select(func.count()).select_from(SaleTransaction))).scalar_one()
    assert after == before  # call()은 절대 데이터 테이블에 쓰지 않는다
    assert job.state == "previewed"
    assert len(job.parsed_items) == 2
    assert job.requested_count == 2


async def test_apply_inserts_rows_and_matches_complex(db_session, mock_sale_api):
    await make_complex(db_session, kapt_code="A1", name="도곡렉슬", sigungu_code="99999")

    job = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202409"})
    applied = await pipeline.apply(db_session, job_id=job.id)

    assert applied.state == "success"
    assert applied.added_count == 2
    assert applied.updated_count == 0

    rows = (
        await db_session.execute(
            select(SaleTransaction, Apartment)
            .join(Apartment, Apartment.id == SaleTransaction.apartment_id)
            .where(SaleTransaction.sgg_cd == "99999")
            .order_by(Apartment.apt_nm)
        )
    ).all()
    assert len(rows) == 2
    by_name = {apartment.apt_nm: apartment for _tx, apartment in rows}
    assert by_name["도곡렉슬"].complex_id == "A1"  # 이름+시군구코드로 유일하게 매칭됨
    assert by_name["은마"].complex_id is None  # 매칭되는 단지가 없으면 원본은 저장하되 complex_id는 NULL


async def test_apply_does_not_link_when_name_is_ambiguous(db_session, mock_sale_api):
    # 같은 (이름, 시군구코드) 조합의 단지가 2개면 - 둘 다 일치하므로 확신할 수 없어 연결하지 않는다.
    await make_complex(db_session, kapt_code="A1", name="도곡렉슬", sigungu_code="99999")
    await make_complex(db_session, kapt_code="A2", name="도곡렉슬", sigungu_code="99999")

    job = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202409"})
    await pipeline.apply(db_session, job_id=job.id)

    apartment = (
        await db_session.execute(select(Apartment).where(Apartment.apt_nm == "도곡렉슬", Apartment.sgg_cd == "99999"))
    ).scalar_one()
    assert apartment.complex_id is None


async def test_recollecting_same_data_updates_instead_of_duplicating(db_session, mock_sale_api):
    job1 = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202409"})
    await pipeline.apply(db_session, job_id=job1.id)

    job2 = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202409"})
    applied2 = await pipeline.apply(db_session, job_id=job2.id)

    assert applied2.added_count == 0
    assert applied2.updated_count == 2  # 자연키가 같으므로 전부 UPDATE, 중복 삽입 없음

    count = (
        await db_session.execute(
            select(func.count()).select_from(SaleTransaction).where(SaleTransaction.sgg_cd == "99999")
        )
    ).scalar_one()
    assert count == 2  # 두 번 수집했어도 행은 2개 그대로


async def test_cannot_apply_same_job_twice(db_session, mock_sale_api):
    job = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202409"})
    await pipeline.apply(db_session, job_id=job.id)

    with pytest.raises(PipelineError):
        await pipeline.apply(db_session, job_id=job.id)


async def test_call_with_upstream_error_response_is_marked_failed(db_session, monkeypatch):
    error_xml = """<?xml version="1.0" encoding="UTF-8"?><OpenAPI_ServiceResponse><cmmMsgHeader><errMsg>NO_OPENAPI_SERVICE_ERROR</errMsg><returnReasonCode>12</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>"""

    async def _fake(lawd_cd, deal_ymd, page_no=1, num_of_rows=100):
        return {"ok": True, "status_code": 400, "content_type": "application/xml", "json": None, "raw": error_xml}

    monkeypatch.setattr(apartment_sale_service, "get_apartment_sales", _fake)

    job = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202409"})
    assert job.state == "failed"
    assert job.error_title is not None


async def test_call_with_connection_error_is_recorded(db_session, monkeypatch):
    async def _fake(*args, **kwargs):
        return {"ok": False, "error": "connection_error", "detail": "timeout"}

    monkeypatch.setattr(apartment_sale_service, "get_apartment_sales", _fake)

    job = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202409"})
    assert job.state == "failed"
    assert "timeout" in job.error_detail


async def test_jobs_are_logged_for_history_view(db_session, mock_sale_api):
    # kind="sale" 필터만으로는 같은 DB에 이미 쌓여 있을 수 있는 다른 sale job과 섞일 수 있으니,
    # 전체 개수가 아니라 "방금 만든 job이 이력에 보이는지"만 확인한다.
    job = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202409"})
    jobs = await pipeline.list_jobs(db_session, kind="sale", state=None, page=1, size=50)
    assert any(j.id == job.id for j in jobs)
    assert all(j.kind == "sale" for j in jobs)


async def test_apply_clears_parsed_items_and_raw_response_on_success(db_session, mock_sale_api):
    job = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202409"})
    assert job.parsed_items and job.raw_response  # 미리보기 중에는 저장 버튼용으로 유지된다

    applied = await pipeline.apply(db_session, job_id=job.id)

    assert applied.state == "success"
    assert applied.parsed_items is None
    assert applied.raw_response is None


async def test_stale_preview_cannot_be_applied_and_is_marked_expired(db_session, mock_sale_api):
    from datetime import datetime, timedelta, timezone

    job = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202409"})
    job.requested_at = datetime.now(timezone.utc) - pipeline.PREVIEW_TTL - timedelta(minutes=1)
    await db_session.commit()

    with pytest.raises(PipelineError):
        await pipeline.apply(db_session, job_id=job.id)

    await db_session.refresh(job)
    assert job.state == "failed"  # 기존 UI의 '같은 조건으로 재시도'를 그대로 쓸 수 있다
    assert job.parsed_items is None
    assert "만료" in job.error_title


async def test_call_expires_stale_previews_of_other_jobs(db_session, mock_sale_api):
    from datetime import datetime, timedelta, timezone

    old = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202409"})
    old.requested_at = datetime.now(timezone.utc) - pipeline.PREVIEW_TTL - timedelta(days=1)
    await db_session.commit()

    await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202410"})

    await db_session.refresh(old)
    assert old.state == "failed" and old.parsed_items is None


async def test_call_reuses_unexpired_preview_with_same_params(db_session, monkeypatch):
    call_count = 0

    async def _fake(lawd_cd, deal_ymd, page_no=1, num_of_rows=100):
        nonlocal call_count
        call_count += 1
        return _fake_ok_result(SALE_XML)

    monkeypatch.setattr(apartment_sale_service, "get_apartment_sales", _fake)

    job1 = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202409"})
    job2 = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202409"})

    assert job2.id == job1.id  # 외부 API를 다시 부르지 않고 기존 미리보기를 그대로 돌려줌
    assert call_count == 1

    job3 = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202410"})
    assert job3.id != job1.id  # 조건이 다르면 재사용하지 않음
    assert call_count == 2


async def test_call_does_not_reuse_expired_preview(db_session, mock_sale_api):
    from datetime import datetime, timedelta, timezone

    job1 = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202409"})
    job1.requested_at = datetime.now(timezone.utc) - pipeline.PREVIEW_TTL - timedelta(minutes=1)
    await db_session.commit()

    job2 = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202409"})
    assert job2.id != job1.id
    assert job2.state == "previewed"


async def test_trim_job_history_deletes_oldest_terminal_jobs_when_over_cap(db_session, mock_sale_api, monkeypatch):
    from datetime import datetime, timezone

    # 실제 DB를 세이브포인트로 감싸 쓰므로(conftest.py), 기존에 쌓여 있는 행 수를 기준으로 상한을 잡아
    # 이 테스트가 만든 행만으로 초과분(overflow)이 정확히 1이 되게 한다.
    current_total = (await db_session.execute(select(func.count()).select_from(CollectionJob))).scalar_one()
    monkeypatch.setattr(pipeline, "JOB_HISTORY_MAX_ROWS", current_total)

    old_job = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202409"})
    old_job.state = "success"  # previewed/applying은 정리 대상이 아니므로 종결 상태로 만듦
    old_job.requested_at = datetime(1970, 1, 1, tzinfo=timezone.utc)  # 테이블 전체에서 가장 오래됐음을 보장
    await db_session.commit()

    new_job = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202410"})

    deleted = (
        await db_session.execute(select(CollectionJob).where(CollectionJob.id == old_job.id))
    ).scalar_one_or_none()
    assert deleted is None  # 가장 오래된 종결 job이 지워짐

    survivor = (
        await db_session.execute(select(CollectionJob).where(CollectionJob.id == new_job.id))
    ).scalar_one_or_none()
    assert survivor is not None


async def test_trim_job_history_does_not_touch_previewed_jobs(db_session, mock_sale_api, monkeypatch):
    # previewed인 채로 오래되면 expire_stale_previews()가 처리할 몫이고, trim_job_history()는
    # 종결 상태(success/failed/warning)만 지운다 - 갓 만든(previewed) job은 상한을 넘겨도 지워지면 안 된다.
    current_total = (await db_session.execute(select(func.count()).select_from(CollectionJob))).scalar_one()
    monkeypatch.setattr(pipeline, "JOB_HISTORY_MAX_ROWS", current_total)

    job1 = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202409"})
    await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202410"})

    await db_session.refresh(job1)
    assert job1.state == "previewed"  # previewed는 행 수 정리 대상이 아니다


async def test_failed_job_raw_response_is_clipped(db_session, monkeypatch):
    big_error_xml = "<OpenAPI_ServiceResponse>" + "x" * 20000 + "</OpenAPI_ServiceResponse>"

    async def _fake(lawd_cd, deal_ymd, page_no=1, num_of_rows=100):
        return {"ok": True, "status_code": 400, "content_type": "application/xml", "json": None, "raw": big_error_xml}

    monkeypatch.setattr(apartment_sale_service, "get_apartment_sales", _fake)

    job = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202409"})
    assert job.state == "failed"
    assert len(job.raw_response) == pipeline.RAW_RESPONSE_KEEP_CHARS


BAD_AREA_SALE_XML = (
    '<?xml version="1.0" encoding="utf-8" standalone="yes"?><response><header><resultCode>000</resultCode><resultMsg>OK</resultMsg></header>'
    "<body><items>"
    "<item><aptNm>도곡렉슬</aptNm><buildYear>2006</buildYear><dealAmount>215,000</dealAmount><dealDay>28</dealDay>"
    "<dealMonth>9</dealMonth><dealYear>2024</dealYear><excluUseAr>138750.3</excluUseAr><floor>18</floor><jibun>527</jibun>"
    "<sggCd>99999</sggCd><umdNm>도곡동</umdNm></item>"
    "<item><aptNm>은마</aptNm><buildYear>1979</buildYear><dealAmount>262,500</dealAmount><dealDay>30</dealDay>"
    "<dealMonth>9</dealMonth><dealYear>2024</dealYear><excluUseAr>76.79</excluUseAr><floor>4</floor><jibun>316</jibun>"
    "<sggCd>99999</sggCd><umdNm>대치동</umdNm></item>"
    "</items><numOfRows>2</numOfRows><pageNo>1</pageNo><totalCount>2</totalCount></body></response>"
)


async def test_implausible_area_is_excluded_instead_of_crashing_apply(db_session, monkeypatch):
    # 실제로 관찰된 사례: 공식 API가 같은 거래를 excluUseAr이 자릿수가 밀린 값(예: 138750.3㎡)으로 보냄.
    # numeric(7,2) 컬럼 한도를 넘는 값을 그대로 insert하면 apply() 전체가 DataError로 실패하므로,
    # 반영 대상에서 제외되고 나머지 정상 행은 그대로 저장되어야 한다.
    async def _fake(lawd_cd, deal_ymd, page_no=1, num_of_rows=100):
        return _fake_ok_result(BAD_AREA_SALE_XML)

    monkeypatch.setattr(apartment_sale_service, "get_apartment_sales", _fake)

    job = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202409"})
    assert job.state == "previewed"
    assert len(job.parsed_items) == 1  # 도곡렉슬 행은 제외됨
    assert job.failed_count == 1
    assert "비정상적인 전용면적" in job.error_detail

    applied = await pipeline.apply(db_session, job_id=job.id)  # DataError 없이 끝까지 처리되어야 한다
    assert applied.state == "warning"  # 제외된 행이 있었음을 알림 (DataError로 전체가 실패하는 것과는 다름)
    assert applied.added_count == 1


async def test_many_rows_of_one_building_share_a_single_apartment(db_session, mock_sale_api):
    job = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202409"})
    await pipeline.apply(db_session, job_id=job.id)
    job2 = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202409"})
    await pipeline.apply(db_session, job_id=job2.id)

    count = (
        await db_session.execute(select(func.count()).select_from(Apartment).where(Apartment.sgg_cd == "99999"))
    ).scalar_one()
    assert count == 2  # 두 번 수집해도 건물은 도곡렉슬/은마 2개 그대로


def _rent_xml(apt_nm: str, day: str) -> str:
    return (
        '<?xml version="1.0" encoding="utf-8"?><response><header><resultCode>000</resultCode><resultMsg>OK</resultMsg></header>'
        f"<body><items><item><aptNm>{apt_nm}</aptNm><aptSeq>99999-1</aptSeq><buildYear>2006</buildYear><deposit>50,000</deposit>"
        f"<monthlyRent>0</monthlyRent><dealDay>{day}</dealDay><dealMonth>9</dealMonth><dealYear>2024</dealYear>"
        "<excluUseAr>59.97</excluUseAr><floor>7</floor><jibun>527</jibun><sggCd>99999</sggCd><umdNm>도곡동</umdNm></item></items>"
        "<numOfRows>1</numOfRows><pageNo>1</pageNo><totalCount>1</totalCount></body></response>"
    )


async def test_rent_building_is_identified_by_apt_seq_even_if_name_changes(db_session, monkeypatch):
    from app.db.models import RentTransaction
    from app.services import apartment_rent_service

    names = iter(["옛이름아파트", "새이름아파트"])

    async def _fake(lawd_cd, deal_ymd, page_no=1, num_of_rows=100):
        return _fake_ok_result(_rent_xml(next(names), "10"))

    monkeypatch.setattr(apartment_rent_service, "get_apartment_rents", _fake)

    for _ in range(2):  # 같은 계약을 두 번 수집 - 두 번째에는 API가 바뀐 건물명을 준다
        job = await pipeline.call(db_session, kind="rent", params={"lawd_cd": "99999", "deal_ymd": "202409"})
        applied = await pipeline.apply(db_session, job_id=job.id)

    assert applied.added_count == 0 and applied.updated_count == 1  # 중복 삽입 없이 기존 거래로 인식
    rows = (await db_session.execute(select(RentTransaction).where(RentTransaction.sgg_cd == "99999"))).scalars().all()
    assert len(rows) == 1
    apartments = (await db_session.execute(select(Apartment).where(Apartment.apt_seq == "99999-1"))).scalars().all()
    assert len(apartments) == 1


async def test_rematch_links_building_not_every_transaction(db_session, mock_sale_api):
    # 단지가 없는 상태로 수집 -> 건물은 미연결
    job = await pipeline.call(db_session, kind="sale", params={"lawd_cd": "99999", "deal_ymd": "202409"})
    await pipeline.apply(db_session, job_id=job.id)
    await make_complex(db_session, kapt_code="R1", name="도곡렉슬", sigungu_code="99999")

    preview = await pipeline.call(db_session, kind="rematch", params={"sgg_cd": "99999", "target": "sale"})
    assert preview.state == "previewed"
    assert preview.requested_count == 1  # 새로 연결될 거래 행 수
    applied = await pipeline.apply(db_session, job_id=preview.id)

    assert applied.updated_count == 1
    apartment = (
        await db_session.execute(select(Apartment).where(Apartment.apt_nm == "도곡렉슬", Apartment.sgg_cd == "99999"))
    ).scalar_one()
    assert apartment.complex_id == "R1"


async def test_complex_list_service_error_envelope_is_not_reported_as_empty_region(db_session, monkeypatch):
    """공식 API가 OpenAPI_ServiceResponse 오류 봉투(예: HTTP_ERROR)를 주면, '해당 지역에 단지가 없다'로
    단정하지 말고 실제 오류 사유를 보여줘야 한다."""
    error_body = {
        "ok": True,
        "status_code": 200,
        "content_type": "application/json",
        "json": {
            "OpenAPI_ServiceResponse": {
                "cmmMsgHeader": {"errMsg": "HTTP_ERROR", "returnAuthMsg": "HTTP 에러", "returnReasonCode": "04"}
            }
        },
        "raw": "{}",
    }

    async def _fake(sigungu_code, page_no=1, num_of_rows=100):
        return error_body

    monkeypatch.setattr(complex_service, "get_apartment_complexes", _fake)

    job = await pipeline.call(db_session, kind="complex_list", params={"sigungu_code": "11680"})
    assert job.state == "failed"
    assert job.error_title == "공식 API 오류 응답"
    assert "HTTP 에러" in job.error_detail and "returnReasonCode=04" in job.error_detail
    assert "등록된 단지가 없습니다" not in job.error_detail


async def test_complex_list_apply_batches_inserts_and_dedupes_repeated_kapt_code(db_session, monkeypatch):
    """단지 목록 적용은 단지 하나당 INSERT를 따로 하지 않고 여러 건을 한 INSERT로 묶는다.
    같은 kapt_code가 페이지 중복 등으로 두 번 오면 ON CONFLICT DO UPDATE가 같은 키를 두 번
    건드려 에러가 나므로, 먼저 중복을 접어야 한다(나중 값이 이김)."""
    from app.db.models import Complex

    await make_complex(db_session, kapt_code="A1", name="옛이름", sigungu_code="11680")

    items_json = {
        "response": {
            "body": {
                "totalCount": 3,
                "items": [
                    {"kaptCode": "A1", "kaptName": "새이름", "bjdCode": "1168010100"},
                    {"kaptCode": "A2", "kaptName": "둔촌주공", "bjdCode": "1168010200"},
                    {"kaptCode": "A1", "kaptName": "최종이름", "bjdCode": "1168010100"},
                ],
            }
        }
    }

    async def _fake(sigungu_code, page_no=1, num_of_rows=100):
        return {"ok": True, "status_code": 200, "content_type": "application/json", "json": items_json, "raw": "{}"}

    monkeypatch.setattr(complex_service, "get_apartment_complexes", _fake)

    job = await pipeline.call(db_session, kind="complex_list", params={"sigungu_code": "11680"})
    applied = await pipeline.apply(db_session, job_id=job.id)

    assert applied.state == "success"
    assert applied.added_count == 1  # A2만 신규
    assert applied.updated_count == 1  # A1은 (중복 제거 후) 한 번만 업데이트로 집계

    a1 = (await db_session.execute(select(Complex).where(Complex.kapt_code == "A1"))).scalar_one()
    assert a1.name == "최종이름"  # 중복 중 나중 값이 이김
    a2 = (await db_session.execute(select(Complex).where(Complex.kapt_code == "A2"))).scalar_one()
    assert a2.name == "둔촌주공"
