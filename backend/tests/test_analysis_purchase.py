"""매수 평가(analyze_purchase) 계산 테스트: 순수 함수 + DB 통합 + 에이전트 연결."""

from datetime import date

import pytest

from app.analysis import internal_data, purchase as pc
from app.analysis.agent import AnalysisAgent
from app.analysis.internal_data import AnalysisContext, ToolArgumentError
from app.analysis.money import format_manwon
from tests.analysis_helpers import FakeLLM, add_rent, add_sale, call, final_answer
from tests.conftest import make_complex, make_user

D = date


def sale(y, m, d, amount, floor=5):
    return {"date": D(y, m, d), "amount": amount, "area": 59.96, "floor": floor}


# --- 순수 함수 ---------------------------------------------------------------


def test_floor_band():
    assert pc.floor_band(3) == "1~5층"
    assert pc.floor_band(10) == "6~10층"
    assert pc.floor_band(25) == "21층 이상"
    assert pc.floor_band(None) is None and pc.floor_band(0) is None and pc.floor_band(-1) is None


def test_format_manwon():
    assert format_manwon(117800) == "11억 7,800만원"
    assert format_manwon(120000) == "12억원"
    assert format_manwon(9500) == "9,500만원"
    assert format_manwon(None) is None


def test_purchase_context_rank_and_same_floor_band():
    own = sale(2023, 6, 28, 117800, floor=3)
    records = [
        own,
        sale(2023, 5, 1, 110000, 4),
        sale(2023, 5, 20, 112000, 2),
        sale(2023, 6, 10, 115000, 5),
        sale(2023, 7, 15, 122600, 19),
        sale(2023, 8, 1, 120000, 15),
        sale(2023, 9, 1, 117000, 4),
    ]
    ctx, notes = pc.purchase_context(records, D(2023, 6, 28), 117800, None, own)
    assert ctx["window_days"] == 90 and ctx["count"] == 6  # 본인 거래는 비교 대상에서 제외
    assert ctx["floor"]["floor"] == 3 and ctx["floor"]["band"] == "1~5층"  # 층을 안 줘도 DB의 본인 거래에서 가져온다
    assert ctx["floor"]["same_band_count"] == 4
    assert ctx["price_rank_pct"] == 67  # 6건 중 4건이 매수가 이하
    assert all(r["date"] != "2023-06-28" for r in ctx["nearby_transactions"])


def test_purchase_context_widens_window_and_flags_small_sample():
    records = [sale(2023, 6, 28, 117800), sale(2023, 2, 1, 109000)]
    ctx, notes = pc.purchase_context(records, D(2023, 6, 28), 117800, 5, records[0])
    assert ctx["median"] is None and ctx["price_rank_pct"] is None
    assert any("신뢰도가 낮" in n for n in notes)


def test_reference_price_prefers_floor_band_then_widens():
    asof = D(2026, 12, 1)
    recs = [sale(2026, 9, 1, 190000, 3), sale(2026, 10, 1, 194000, 4), sale(2026, 11, 1, 200000, 2), sale(2026, 11, 5, 230000, 20)]
    ref = pc.reference_price(recs, asof, "1~5층")
    assert ref["floor_adjusted"] and ref["price"] == 194000 and ref["window_months"] == 3
    # 같은 층 구간이 부족하면 전체 층으로 폴백하고 층 보정이 없다고 표시
    ref2 = pc.reference_price(recs, asof, "16~20층")
    assert not ref2["floor_adjusted"] and "층 보정 없음" in ref2["basis"]
    assert pc.reference_price([sale(2020, 1, 1, 1)], asof, None) is None


def test_performance_with_deposit_and_costs():
    perf, notes = pc.performance(117800, 62000, None, 182500, 3.47)
    assert perf["invested"] == 55800 and perf["profit"] == 64700
    assert perf["roi_pct"] == 115.9 and perf["jeonse_ratio_at_purchase_pct"] == 52.6
    assert perf["annualized_roi_pct"] == pytest.approx(24.8, abs=0.2)
    assert any("제외한 단순 계산" in n for n in notes)

    perf2, notes2 = pc.performance(117800, 62000, 3000, 182500, 3.47)  # 사용자가 알려준 추가 비용 3,000만원
    assert perf2["invested"] == 58800 and perf2["profit"] == 61700
    assert not any("제외한 단순 계산" in n for n in notes2)


def test_performance_without_deposit_does_not_guess():
    perf, notes = pc.performance(100000, None, None, 150000, 2.0)
    assert perf["price_change_pct"] == 50.0 and perf["roi_pct"] is None and perf["invested"] is None
    assert any("전세보증금" in n for n in notes)


def test_performance_short_holding_has_no_annualized():
    perf, notes = pc.performance(100000, 50000, None, 110000, 0.5)
    assert perf["roi_pct"] == 20.0 and perf["annualized_roi_pct"] is None


def test_risk_drawdown_and_shortfall():
    series = [
        {"period": "2024Q1", "median": 120000, "count": 3, "low_sample": False},
        {"period": "2024Q2", "median": 140000, "count": 4, "low_sample": False},
        {"period": "2024Q3", "median": 126000, "count": 3, "low_sample": False},
        {"period": "2024Q4", "median": 5, "count": 1, "low_sample": True},  # 표본 부족 구간은 무시
    ]
    r, _ = pc.risk(series, "분기", 117800, 62000, 55000)
    assert r["max_drawdown_pct"] == -10.0 and r["max_drawdown_period"] == "2024Q3"
    assert r["deposit_shortfall_if_market_below"] == 7000  # 현재 전세 시세가 보증금보다 낮아 부족한 금액
    r2, _ = pc.risk(series, "분기", 117800, 62000, 70000)
    assert r2["deposit_shortfall_if_market_below"] == 0


def test_price_moves_picks_coarser_granularity_for_sparse_data():
    recs = []
    for y, base in ((2022, 100000), (2023, 110000), (2024, 130000)):
        for m in (1, 5, 9):
            recs.append(sale(y, m, 3, base))
    out = pc.price_moves(recs)
    assert out["granularity"] == "연" and out["sufficient_periods"] == 3
    assert out["moves"][0]["change_pct"] == 18.2 and out["moves"][0]["around_date_hint"] == "2024-01"


# --- DB 통합 -----------------------------------------------------------------


async def _ctx(db):
    c = await make_complex(db, kapt_code="PU_T1", name="매수테스트", sigungu_code="11680")
    c.address = "서울특별시 강남구 개포동 1"
    u = await make_user(db, email="pu1@example.com")
    return AnalysisContext(db=db, complex=c, user_id=u.id)


async def _seed(db):
    for i, (m, amt, fl) in enumerate([(3, 100000, 4), (4, 101000, 3), (5, 103000, 8), (6, 105000, 5)]):
        await add_sale(db, "PU_T1", 2023, m, 5 + i, amt, area=84.97, floor=fl)
    await add_sale(db, "PU_T1", 2023, 6, 28, 106000, area=84.97, floor=3)  # 사용자의 매수 거래
    await add_sale(db, "PU_T1", 2023, 7, 20, 108000, area=84.97, floor=12)
    for i, amt in enumerate([150000, 152000, 154000, 156000]):
        await add_sale(db, "PU_T1", 2026, 9, 1 + i, amt, area=84.97, floor=3 + i)
    await add_sale(db, "PU_T1", 2026, 9, 9, 999999, area=84.97, floor=3, cdeal="O")  # 해제 거래 제외
    await add_sale(db, "PU_T1", 2026, 9, 10, 80000, area=59.0, floor=3)  # 다른 면적 제외
    for i, dep in enumerate([55000, 56000, 57000]):
        await add_rent(db, "PU_T1", 2023, 6, 1 + i, dep, area=84.97, seq=f"a{i}")
    for i, dep in enumerate([75000, 76000, 77000]):
        await add_rent(db, "PU_T1", 2026, 9, 1 + i, dep, area=84.97, seq=f"b{i}")
    # 구 전체(다른 단지, 매칭 안 된 거래 포함) - 면적 ±3㎡ 이내만 지역 집계에 들어간다
    for i, amt in enumerate([90000, 91000, 92000]):
        await add_sale(db, None, 2023, 6, 1 + i, amt, area=85.5, floor=5)
    for i, amt in enumerate([120000, 121000, 122000]):
        await add_sale(db, None, 2026, 9, 1 + i, amt, area=85.5, floor=5)
    await add_sale(db, None, 2026, 9, 20, 500000, area=120.0, floor=5)  # 면적대가 달라 제외


async def test_analyze_purchase_end_to_end(db_session, monkeypatch):
    ctx = await _ctx(db_session)
    await _seed(db_session)
    monkeypatch.setattr(internal_data, "date", type("D", (date,), {"today": staticmethod(lambda: date(2026, 12, 1))}))

    r = await internal_data.analyze_purchase(ctx, "2023-06-28", 106000, 84.97, None, 55000, None, None)
    assert r["status"] == "ok"
    assert r["inputs"]["price_text"] == "10억 6,000만원" and r["inputs"]["jeonse_deposit_text"] == "5억 5,000만원"
    assert r["purchase_trade_in_db"] == {"found": True, "floor": 3}
    assert r["purchase_context"]["floor"]["band"] == "1~5층"
    perf = r["performance"]
    # 최근 3개월 같은 면적·같은 층 구간(1~5층: 3·4·5층) 중위값. 해제 거래와 다른 면적은 제외된다.
    assert perf["reference_price"] == 152000 and r["after_purchase"]["reference"]["floor_adjusted"] is True
    assert perf["invested"] == 51000 and perf["profit"] == 46000 and perf["roi_pct"] == 90.2
    assert r["rent"]["jeonse"]["recent_market_minus_deposit"] == 21000
    d = r["district"]
    assert d["district_change_pct"] is not None and d["district_change_pct"] > 0  # 120㎡(면적대 밖)는 집계에서 제외
    assert d["district_recent_median"] < 200000  # 500,000짜리 120㎡ 거래가 섞이지 않았다
    assert d["relative_pp"] is not None and "강남구" in d["scope"]
    assert len(str(r)) < 12000


async def test_analyze_purchase_reports_when_trade_not_in_db(db_session, monkeypatch):
    ctx = await _ctx(db_session)
    await _seed(db_session)
    r = await internal_data.analyze_purchase(ctx, "2023-06-28", 999000, 84.97)
    assert r["purchase_trade_in_db"]["found"] is False
    assert any("찾지 못했습니다" in n for n in r["notes"])


async def test_analyze_purchase_no_data_and_bad_args(db_session):
    ctx = await _ctx(db_session)
    r = await internal_data.analyze_purchase(ctx, "2023-06-28", 100000, 59.96)
    assert r["status"] == "no_data" and "보유 면적" in r["notes"][0]
    for bad in (
        dict(purchase_date="2023.06.28", price=100000),
        dict(purchase_date="2999-01-01", price=100000),
        dict(purchase_date="2023-06-28", price=100000, jeonse_deposit=100000),
        dict(purchase_date="2023-06-28", price=100000, as_of="2023-01-01"),
    ):
        with pytest.raises(ToolArgumentError):
            await internal_data.analyze_purchase(ctx, area=84.97, **bad)


# --- 에이전트 연결 -------------------------------------------------------------


async def test_agent_returns_report_and_verdict(db_session):
    ctx = await _ctx(db_session)
    await _seed(db_session)
    args = {"purchase_date": "2023-06-28", "price": 106000, "area": 84.97, "jeonse_deposit": 55000}
    llm = FakeLLM([[call("analyze_purchase", args)]], final=final_answer(verdict="긍정적"))
    result = await AnalysisAgent(llm, ctx, complex_id="PU_T1").run("2023.06.28에 10억 6,000만원에 전세 5억 5,000만원 끼고 샀어. 잘한 선택이야?")
    assert result.answer.verdict == "긍정적"
    blocks = {b["id"]: b for b in result.report["blocks"]}
    assert result.report["version"] == 2 and "purchase-core" in blocks
    # 데이터가 적은 시드에서는 추이 차트 점이 4개 미만이라 만들지 않고, 매수 평가면 시세 블록도 중복해서 만들지 않는다
    assert "purchase-trend" not in blocks and "sale-stats" not in blocks
    assert result.report["header"].startswith("2023-06-28 매수")
    assert [i["label"] for i in blocks["purchase-core"]["items"]] == ["매수가", "현재 추정가", "투자금 대비 수익률", "가격 적정성"]
    assert result.warnings == []  # 요약/세부 문구가 단순해 숫자 검증 경고 없음
