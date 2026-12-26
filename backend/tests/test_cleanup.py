"""구 단위 '매칭 안 된 데이터 정리'(cleanup) 검증. 외부 API를 전혀 부르지 않는 순수 DB 작업이다."""

from sqlalchemy import select

from app.collection import cleanup
from app.db.models import Apartment, CollectionJob, RentTransaction, SaleTransaction
from tests.conftest import auth_headers, make_apartment, make_complex, make_user


async def _add_sale(db_session, apartment, *, deal_amount=100000):
    tx = SaleTransaction(
        apartment_id=apartment.id, floor=1, deal_year=2024, deal_month=9, deal_day=1,
        deal_amount=deal_amount, sgg_cd=apartment.sgg_cd,
    )
    db_session.add(tx)
    await db_session.commit()
    return tx


async def _add_rent(db_session, apartment, *, deposit=50000):
    tx = RentTransaction(
        apartment_id=apartment.id, floor=1, deal_year=2024, deal_month=9, deal_day=1,
        deposit=deposit, monthly_rent=0, sgg_cd=apartment.sgg_cd,
    )
    db_session.add(tx)
    await db_session.commit()
    return tx


async def test_preview_blocked_when_sigungu_has_no_complex(db_session):
    # complexes 테이블에 이 구의 단지 목록이 전혀 없으면 - 매칭 실패가 아니라 시도조차 못 한 것이므로 막는다.
    try:
        await cleanup.preview(db_session, sgg_cd="99998")
        assert False, "CleanupError가 발생해야 한다"
    except cleanup.CleanupError as exc:
        assert "단지 목록" in str(exc)


async def test_preview_counts_only_unmatched(db_session):
    await make_complex(db_session, kapt_code="C1", name="테스트단지", sigungu_code="99999")

    matched = await make_apartment(db_session, complex_id="C1", apt_nm="테스트단지", sgg_cd="99999")
    unmatched = await make_apartment(db_session, complex_id=None, apt_nm="미매칭단지", sgg_cd="99999")
    await _add_sale(db_session, matched)
    await _add_sale(db_session, unmatched)
    await _add_rent(db_session, unmatched)

    result = await cleanup.preview(db_session, sgg_cd="99999")

    assert result == {"apartmentCount": 1, "saleCount": 1, "rentCount": 1}


async def test_confirm_deletes_only_unmatched_and_keeps_matched(db_session):
    await make_complex(db_session, kapt_code="C2", name="테스트단지2", sigungu_code="99999")
    matched = await make_apartment(db_session, complex_id="C2", apt_nm="테스트단지2", sgg_cd="99999")
    unmatched = await make_apartment(db_session, complex_id=None, apt_nm="미매칭단지2", sgg_cd="99999")
    await _add_sale(db_session, matched)
    await _add_sale(db_session, unmatched)
    await _add_rent(db_session, unmatched)

    job = await cleanup.confirm(db_session, sgg_cd="99999")

    assert job.kind == "cleanup"
    assert job.state == "success"
    assert job.requested_count == 1  # 지워진 건물(apartments) 수
    assert job.updated_count == 1  # 같이 지워진 건물 수(건수만 기록)
    assert job.added_count == 2  # 지워진 거래 수(매매 1 + 전월세 1)

    remaining_apartments = (await db_session.execute(select(Apartment.id).where(Apartment.sgg_cd == "99999"))).scalars().all()
    assert remaining_apartments == [matched.id]  # 매칭된 건물은 그대로 남는다

    remaining_sales = (
        await db_session.execute(select(SaleTransaction.apartment_id).where(SaleTransaction.sgg_cd == "99999"))
    ).scalars().all()
    assert remaining_sales == [matched.id]

    remaining_rents = (
        await db_session.execute(select(RentTransaction).where(RentTransaction.sgg_cd == "99999"))
    ).scalars().all()
    assert remaining_rents == []


async def test_confirm_blocked_when_sigungu_has_no_complex(db_session):
    try:
        await cleanup.confirm(db_session, sgg_cd="99997")
        assert False, "CleanupError가 발생해야 한다"
    except cleanup.CleanupError:
        pass


async def test_cleanup_endpoints_via_http(client, db_session):
    admin = await make_user(db_session, email="cleanup-admin@example.com", role="admin")
    await make_complex(db_session, kapt_code="C3", name="테스트단지3", sigungu_code="99996")
    unmatched = await make_apartment(db_session, complex_id=None, apt_nm="미매칭단지3", sgg_cd="99996")
    await _add_sale(db_session, unmatched)

    preview_res = await client.post("/api/admin/cleanup/99996/preview", headers=auth_headers(admin))
    assert preview_res.status_code == 200
    assert preview_res.json() == {"apartmentCount": 1, "saleCount": 1, "rentCount": 0}

    confirm_res = await client.post("/api/admin/cleanup/99996/confirm", headers=auth_headers(admin))
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["state"] == "success"
    assert body["deletedApartmentCount"] == 1
    assert body["deletedTransactionCount"] == 1

    job = await db_session.get(CollectionJob, body["jobId"])
    assert job.kind == "cleanup"
    assert job.request_params == {"sgg_cd": "99996"}


async def test_cleanup_endpoint_blocked_for_unknown_sigungu(client, db_session):
    admin = await make_user(db_session, email="cleanup-admin2@example.com", role="admin")
    res = await client.post("/api/admin/cleanup/99995/preview", headers=auth_headers(admin))
    assert res.status_code == 400
    assert res.json()["detail"]["code"] == "CLEANUP_BLOCKED"
