"""HTTP 레이어 테스트 - httpx AsyncClient로 실제 FastAPI 앱에 요청을 보낸다."""

from app.db.models import Complex, SaleTransaction
from app.services import official_price_service
from tests.conftest import auth_headers, make_apartment, make_complex, make_user


async def test_me_requires_auth(client):
    res = await client.get("/api/auth/me")
    assert res.status_code == 401


async def test_me_returns_current_user(client, db_session):
    user = await make_user(db_session, email="user1@example.com")
    res = await client.get("/api/auth/me", headers=auth_headers(user))
    assert res.status_code == 200
    assert res.json()["email"] == "user1@example.com"
    assert res.json()["role"] == "user"


async def test_admin_endpoint_rejects_regular_user(client, db_session):
    user = await make_user(db_session, email="user2@example.com", role="user")
    res = await client.get("/api/admin/datasets", headers=auth_headers(user))
    assert res.status_code == 403


async def test_admin_endpoint_allows_admin(client, db_session):
    admin = await make_user(db_session, email="admin@example.com", role="admin")
    res = await client.get("/api/admin/datasets", headers=auth_headers(admin))
    assert res.status_code == 200
    body = res.json()
    assert "sale" in body and "rent" in body and "complex" in body


async def test_favorites_are_isolated_per_user(client, db_session):
    user1 = await make_user(db_session, email="fav1@example.com")
    user2 = await make_user(db_session, email="fav2@example.com")
    complex_a = await make_complex(db_session, kapt_code="FAV_A", name="단지A", sigungu_code="11680")

    res = await client.post(
        "/api/complexes/favorites", json={"complexId": complex_a.kapt_code}, headers=auth_headers(user1)
    )
    assert res.status_code == 201
    assert res.json()["count"] == 1

    res_user2 = await client.get("/api/complexes/favorites", headers=auth_headers(user2))
    assert res_user2.json()["count"] == 0  # user1이 추가한 관심 단지가 user2에게는 안 보임

    res_user1 = await client.get("/api/complexes/favorites", headers=auth_headers(user1))
    assert res_user1.json()["count"] == 1


async def test_add_favorite_rejects_unknown_complex(client, db_session):
    user = await make_user(db_session, email="fav3@example.com")
    res = await client.post("/api/complexes/favorites", json={"complexId": "NOPE"}, headers=auth_headers(user))
    assert res.status_code == 404


async def test_active_complex_switch(client, db_session):
    user = await make_user(db_session, email="switch@example.com")
    complex_a = await make_complex(db_session, kapt_code="SW_A", name="전환단지", sigungu_code="11680")

    res = await client.patch(
        "/api/session/active-complex", json={"complexId": complex_a.kapt_code}, headers=auth_headers(user)
    )
    assert res.status_code == 200
    assert res.json()["activeComplexId"] == "SW_A"

    me = await client.get("/api/auth/me", headers=auth_headers(user))
    assert me.json()["lastActiveComplex"] == "SW_A"


async def test_search_complexes_missing_info_filters_uncollected(client, db_session):
    collected = await make_complex(db_session, kapt_code="INFO_OK", name="정보있음", sigungu_code="11680")
    collected.raw_basic = {"kaptCode": "INFO_OK"}
    db_session.add(collected)
    await db_session.commit()
    await make_complex(db_session, kapt_code="INFO_NO", name="정보없음", sigungu_code="11680")

    res_all = await client.get("/api/complexes/search", params={"sigungu_code": "11680"})
    assert {c["id"] for c in res_all.json()["items"]} == {"INFO_OK", "INFO_NO"}

    res_missing = await client.get(
        "/api/complexes/search", params={"sigungu_code": "11680", "missing_info": "true"}
    )
    assert [c["id"] for c in res_missing.json()["items"]] == ["INFO_NO"]


async def test_transactions_and_stats_use_only_matched_complex_rows(client, db_session):
    complex_a = await make_complex(db_session, kapt_code="STAT_A", name="통계단지", sigungu_code="11680")
    matched = await make_apartment(db_session, complex_id=complex_a.kapt_code, apt_nm="통계단지", umd_nm="역삼동")
    other = await make_apartment(db_session, complex_id=None, apt_nm="다른단지", umd_nm="역삼동")
    db_session.add_all(
        [
            SaleTransaction(
                apartment_id=matched.id, sgg_cd="11680", floor=1,
                deal_year=2024, deal_month=9, deal_day=1, deal_amount=100000,
            ),
            SaleTransaction(
                apartment_id=matched.id, sgg_cd="11680", floor=2,
                deal_year=2024, deal_month=9, deal_day=2, deal_amount=120000,
            ),
            SaleTransaction(
                apartment_id=other.id, sgg_cd="11680", floor=3,
                deal_year=2024, deal_month=9, deal_day=3, deal_amount=999999,
            ),
        ]
    )
    await db_session.commit()

    res = await client.get(f"/api/complexes/{complex_a.kapt_code}/stats", params={"deal_type": "매매"})
    assert res.status_code == 200
    body = res.json()
    assert body["count"] == 2  # complex_id가 None인 행은 집계에서 제외됨
    assert body["avg"] == 110000.0
    assert body["max"] == 120000

    res = await client.get(f"/api/complexes/{complex_a.kapt_code}/transactions", params={"deal_type": "매매"})
    items = res.json()["items"]
    assert len(items) == 2
    assert all(item["amount"] in (100000, 120000) for item in items)


async def test_monthly_series_groups_by_month(client, db_session):
    complex_a = await make_complex(db_session, kapt_code="MON_A", name="월별단지", sigungu_code="11680")
    apartment = await make_apartment(db_session, complex_id=complex_a.kapt_code, apt_nm="월별단지", umd_nm="", jibun="")
    db_session.add_all(
        [
            SaleTransaction(
                apartment_id=apartment.id, sgg_cd="11680", floor=1,
                deal_year=2024, deal_month=9, deal_day=1, deal_amount=100000,
            ),
            SaleTransaction(
                apartment_id=apartment.id, sgg_cd="11680", floor=2,
                deal_year=2024, deal_month=9, deal_day=5, deal_amount=200000,
            ),
            SaleTransaction(
                apartment_id=apartment.id, sgg_cd="11680", floor=3,
                deal_year=2024, deal_month=10, deal_day=1, deal_amount=150000,
            ),
        ]
    )
    await db_session.commit()

    res = await client.get(f"/api/complexes/{complex_a.kapt_code}/monthly", params={"deal_type": "매매"})
    points = res.json()["points"]
    assert points == [
        {"month": "24.09", "date": "2024-09-03", "avgAmount": 150000.0, "volume": 2, "max": 200000, "min": 100000},
        {"month": "24.10", "date": "2024-10-01", "avgAmount": 150000.0, "volume": 1, "max": 150000, "min": 150000},
    ]


def _fake_official_price_result(field: list[dict]) -> dict:
    """브이월드 응답 형태를 그대로 흉내낸다 - 결과가 없으면 apartHousingPrices 래퍼 자체가 빠진다(실제 API로 확인됨)."""
    if field:
        body = {
            "apartHousingPrices": {
                "field": field, "pageNo": "1", "resultCode": "", "totalCount": str(len(field)),
                "numOfRows": "1000", "resultMsg": "",
            }
        }
    else:
        body = {"response": {"pageNo": "1", "resultCode": "", "totalCount": "0", "numOfRows": "1000", "resultMsg": ""}}
    return {"ok": True, "status_code": 200, "content_type": "application/json", "json": body, "raw": str(body)}


def _official_price_field(dong: str, ho: str, year: int, price_manwon: int, area: str = "84.92") -> dict:
    return {
        "stdrYear": str(year), "aphusSeCodeNm": "아파트", "prvuseAr": area,
        "ldCode": "9999900000", "pblntfPc": str(price_manwon * 10000),
        "pnu": "9999900000105190000", "hoNm": ho, "dongNm": dong, "aphusNm": "공시단지",
    }


async def test_official_price_units_and_history_are_fetched_live_not_from_db(client, db_session, monkeypatch):
    from datetime import date

    complex_a = Complex(
        kapt_code="OFF_A", name="공시단지", sigungu_code="99999", bjd_code="9999900000",
        address="서울특별시 공시구 공시동 101-1",
    )
    db_session.add(complex_a)
    await db_session.commit()

    latest_year = date.today().year

    async def _fake(pnu, dong_nm=None, ho_nm=None, std_year=None, page_no=1, num_of_rows=1000):
        if dong_nm is None and ho_nm is None:
            if std_year == str(latest_year):
                return _fake_official_price_result(
                    [_official_price_field("101", "101", latest_year, 95000), _official_price_field("101", "102", latest_year, 70000)]
                )
            return _fake_official_price_result([])
        if dong_nm == "101" and ho_nm == "101":
            return _fake_official_price_result(
                [_official_price_field("101", "101", 2023, 90000), _official_price_field("101", "101", latest_year, 95000)]
            )
        return _fake_official_price_result([])

    monkeypatch.setattr(official_price_service, "get_official_price", _fake)

    res = await client.get(f"/api/complexes/{complex_a.kapt_code}/official-price/units")
    assert res.status_code == 200
    units = res.json()["units"]
    assert {"dongNm": "101", "hoNm": "101", "excluUseAr": 84.92} in units
    assert {"dongNm": "101", "hoNm": "102", "excluUseAr": 84.92} in units

    res = await client.get(
        f"/api/complexes/{complex_a.kapt_code}/official-price/history", params={"dong": "101", "ho": "101"}
    )
    assert res.status_code == 200
    history = res.json()["history"]
    assert history[0]["year"] == "2023"
    assert history[0]["changePct"] is None  # 전년 데이터 없음
    assert history[1]["year"] == str(latest_year)
    assert history[1]["changePct"] == 5.6  # (95000-90000)/90000*100


async def test_official_price_units_rejects_complex_without_address(client, db_session):
    complex_a = await make_complex(db_session, kapt_code="OFF_NOADDR", name="주소없음단지", sigungu_code="99999")
    res = await client.get(f"/api/complexes/{complex_a.kapt_code}/official-price/units")
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == "PNU_UNAVAILABLE"


async def test_coverage_summary_and_months(client, db_session):
    from datetime import datetime, timezone

    from app.db.models import CollectionJob, RentTransaction

    admin = await make_user(db_session, email="coverage-admin@example.com", role="admin")
    headers = auth_headers(admin)
    code = "11999"  # 실제 서울 구 코드와 겹치지 않는 테스트용 코드

    apartment = await make_apartment(db_session, complex_id=None, apt_nm="테스트", sgg_cd=code, umd_nm="동", jibun="1")

    def sale(day: int, month: int, amount: int) -> SaleTransaction:
        return SaleTransaction(
            apartment_id=apartment.id, sgg_cd=code, floor=1, deal_year=2025, deal_month=month,
            deal_day=day, deal_amount=amount,
        )

    db_session.add_all([sale(1, 1, 100), sale(2, 1, 200), sale(3, 3, 300)])
    db_session.add(
        RentTransaction(
            apartment_id=apartment.id, sgg_cd=code, floor=1, deal_year=2025, deal_month=2, deal_day=1,
            deposit=1, monthly_rent=0,
        )
    )
    db_session.add(
        CollectionJob(
            kind="sale", state="failed", request_params={"lawd_cd": code, "deal_ymd": "202504"},
            requested_at=datetime.now(timezone.utc),
        )
    )
    db_session.add_all(
        [
            Complex(kapt_code=f"{code}-INFO_OK", name="정보있음", sigungu_code=code, raw_basic={"kaptCode": "x"}),
            Complex(kapt_code=f"{code}-INFO_NO", name="정보없음", sigungu_code=code),
        ]
    )
    await db_session.commit()

    res = await client.get("/api/admin/coverage/summary", headers=headers)
    assert res.status_code == 200
    body = res.json()
    assert body["toYm"]
    d = next(x for x in body["districts"] if x["sggCd"] == code)
    assert d["sale"]["storedCount"] == 3
    assert (d["sale"]["rangeFrom"], d["sale"]["rangeTo"]) == ("202501", "202503")
    assert d["sale"]["unmatchedCount"] == 3
    assert d["sale"]["lastJob"]["state"] == "failed"
    assert d["rent"]["storedCount"] == 1
    assert d["complex"]["storedCount"] == 2
    assert d["complex"]["missingInfoCount"] == 1  # raw_basic이 없는(단지 기본정보 미수집) 단지만

    months = (await client.get(f"/api/admin/coverage/{code}/months", headers=headers)).json()
    assert [(m["ym"], m["count"]) for m in months["sale"]] == [("202501", 2), ("202503", 1)]
    assert [m["ym"] for m in months["rent"]] == ["202502"]

    jobs = (await client.get(f"/api/admin/jobs?sgg={code}", headers=headers)).json()["items"]
    assert len(jobs) == 1 and jobs[0]["sggCd"] == code and jobs[0]["dealYmd"] == "202504"

