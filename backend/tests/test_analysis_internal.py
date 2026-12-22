import pytest

from app.analysis import internal_data
from app.analysis.internal_data import AnalysisContext, ToolArgumentError
from tests.analysis_helpers import add_rent, add_sale
from tests.conftest import make_complex, make_user


async def _ctx(db):
    c = await make_complex(db, kapt_code="AN_T1", name="분석테스트", sigungu_code="11680")
    u = await make_user(db, email="an1@example.com")
    return AnalysisContext(db=db, complex=c, user_id=u.id)


async def test_sale_data_monthly_stats_and_cancelled_excluded(db_session):
    ctx = await _ctx(db_session)
    for i, amt in enumerate([100000, 102000, 104000]):
        await add_sale(db_session, "AN_T1", 2025, 3, i + 1, amt, floor=i + 1)
    await add_sale(db_session, "AN_T1", 2025, 3, 10, 999999, floor=9, cdeal="O")  # 해제 거래는 제외
    await add_sale(db_session, "AN_T1", 2024, 3, 1, 90000)  # 기간 밖

    r = await internal_data.get_sale_data(ctx, "2025", "2025")
    assert r["status"] == "ok"
    assert r["amount"]["summary"]["count"] == 3
    assert r["amount"]["summary"]["max"] == 104000
    assert r["amount"]["monthly"][0]["month"] == "2025-03"
    assert len(r["recent_transactions"]) == 3


async def test_sale_data_no_data(db_session):
    ctx = await _ctx(db_session)
    r = await internal_data.get_sale_data(ctx, "2025-01", "2025-06")
    assert r["status"] == "no_data"
    assert any("거래가 없습니다" in n for n in r["notes"])


async def test_sale_data_small_sample_is_flagged(db_session):
    ctx = await _ctx(db_session)
    await add_sale(db_session, "AN_T1", 2025, 5, 1, 100000)
    r = await internal_data.get_sale_data(ctx, "2025", "2025")
    assert r["status"] == "ok"
    assert any("표본" in n for n in r["notes"])


async def test_sale_data_area_filter(db_session):
    ctx = await _ctx(db_session)
    await add_sale(db_session, "AN_T1", 2025, 5, 1, 100000, area=84.97)
    await add_sale(db_session, "AN_T1", 2025, 5, 2, 70000, area=59.99, floor=2)
    r = await internal_data.get_sale_data(ctx, "2025", "2025", area=59.99)
    assert r["amount"]["summary"]["count"] == 1 and r["amount"]["summary"]["max"] == 70000


async def test_rent_data_splits_jeonse_and_wolse(db_session):
    ctx = await _ctx(db_session)
    await add_rent(db_session, "AN_T1", 2025, 4, 1, 50000)
    await add_rent(db_session, "AN_T1", 2025, 4, 2, 10000, rent=150, floor=2)
    jeonse = await internal_data.get_rent_data(ctx, "전세", "2025", "2025")
    wolse = await internal_data.get_rent_data(ctx, "월세", "2025", "2025")
    assert jeonse["deposit"]["summary"]["count"] == 1 and "monthly_rent" not in jeonse
    assert wolse["monthly_rent"]["summary"]["max"] == 150


async def test_price_statistics_compares_with_previous_period_and_jeonse_ratio(db_session):
    ctx = await _ctx(db_session)
    for i in range(3):
        await add_sale(db_session, "AN_T1", 2024, 6, i + 1, 100000, floor=i + 1)
        await add_sale(db_session, "AN_T1", 2025, 6, i + 1, 110000, floor=i + 1)
        await add_rent(db_session, "AN_T1", 2025, 6, i + 1, 55000, floor=i + 1)
    r = await internal_data.get_price_statistics(ctx, "매매", "2025", "2025")
    assert r["change"]["median_change_pct"] == 10.0
    assert r["jeonse_ratio_pct"]["current"] == 50.0
    assert r["jeonse_ratio_pct"]["previous"] is None  # 직전 기간 전세 표본 없음


async def test_price_statistics_no_change_when_previous_sample_too_small(db_session):
    ctx = await _ctx(db_session)
    for i in range(3):
        await add_sale(db_session, "AN_T1", 2025, 6, i + 1, 110000, floor=i + 1)
    await add_sale(db_session, "AN_T1", 2024, 6, 1, 100000)
    r = await internal_data.get_price_statistics(ctx, "매매", "2025", "2025")
    assert r["change"] is None
    assert any("신뢰도" in n for n in r["notes"])


@pytest.mark.parametrize("bad", ["2025-13", "abc", "2025-02-30", ""])
def test_parse_date_rejects_invalid(bad):
    with pytest.raises(ToolArgumentError):
        internal_data.parse_date(bad, end=False)


def test_parse_range_rejects_reversed():
    with pytest.raises(ToolArgumentError):
        internal_data.parse_range("2025-06", "2025-01")


async def test_official_price_without_address_is_unavailable(db_session):
    ctx = await _ctx(db_session)
    r = await internal_data.get_official_price(ctx, "101", "1001")
    assert r["status"] == "unavailable"


async def test_official_price_history_with_mocked_api(db_session, monkeypatch):
    ctx = await _ctx(db_session)
    ctx.complex.address = "서울특별시 강남구 개포동 12-3"
    ctx.complex.bjd_code = "1168010300"

    async def fake_fetch(pnu, dong_nm=None, ho_nm=None, std_year=None):
        return [{"stdrYear": "2024"}, {"stdrYear": "2025"}]

    def fake_normalize(raw):
        year = int(raw["stdrYear"])
        return {"stdr_year": year, "public_price": 800_000_000 if year == 2024 else 880_000_000}, None

    monkeypatch.setattr(internal_data.official_price_service, "fetch_price_items", fake_fetch)
    monkeypatch.setattr(internal_data, "normalize_official_price_item", fake_normalize)
    r = await internal_data.get_official_price(ctx, "101", "1001")
    assert r["status"] == "ok"
    assert r["history"][-1]["change_pct"] == 10.0


async def test_official_price_guest_skips_favorite_lookup(db_session, monkeypatch):
    """user_id=None(게스트)이면 즐겨찾기 선호 동/호 조회 자체를 건너뛰고, 동/호 없이 호출한 것과 동일하게 동작한다."""
    ctx = await _ctx(db_session)
    ctx.user_id = None
    ctx.complex.address = "서울특별시 강남구 개포동 12-3"
    ctx.complex.bjd_code = "1168010300"

    async def fail_if_called(*a, **k):
        raise AssertionError("게스트는 UserFavoriteComplex를 조회하면 안 된다")

    monkeypatch.setattr(ctx.db, "get", fail_if_called)

    async def fake_fetch(pnu, dong_nm=None, ho_nm=None, std_year=None):
        return [{"stdrYear": "2025", "dongNm": "101", "hoNm": "1001", "excluUseAr": "59.99"}]

    def fake_normalize(raw):
        return {"dong_nm": raw["dongNm"], "ho_nm": raw["hoNm"], "exclu_use_ar": float(raw["excluUseAr"])}, None

    monkeypatch.setattr(internal_data.official_price_service, "fetch_price_items", fake_fetch)
    monkeypatch.setattr(internal_data, "normalize_official_price_item", fake_normalize)

    r = await internal_data.get_official_price(ctx)
    assert r["status"] == "need_unit"


async def test_coverage_reports_ranges_and_areas(db_session):
    ctx = await _ctx(db_session)
    await add_sale(db_session, "AN_T1", 2023, 1, 1, 90000)
    await add_sale(db_session, "AN_T1", 2025, 12, 1, 120000, area=59.99, floor=2)
    cov = await internal_data.describe_coverage(ctx)
    assert cov["sale"] == {"count": 2, "from": "2023-01", "to": "2025-12"}
    assert cov["areas"] == [59.99, 84.97]
