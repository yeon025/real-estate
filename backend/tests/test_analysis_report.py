"""리포트 블록(공통 블록 구조) + 필수 Tool 보충 조회 테스트."""

import json
from datetime import date

import pytest

from app.analysis import external_tools, internal_data, report
from app.analysis.agent import AnalysisAgent
from app.analysis.internal_data import AnalysisContext
from app.analysis.supplement import classify, default_period, missing_calls, question_years
from tests.analysis_helpers import FakeLLM, add_rent, add_sale, call, final_answer
from tests.conftest import make_complex, make_user


async def _ctx(db):
    c = await make_complex(db, kapt_code="RP_T1", name="리포트테스트", sigungu_code="11680")
    u = await make_user(db, email="rp1@example.com")
    return AnalysisContext(db=db, complex=c, user_id=u.id)


async def _seed(db):
    for m in (1, 2, 3, 4, 5, 6):
        for d, amt in ((3, 100000 + m * 1000), (12, 101000 + m * 1000), (20, 102000 + m * 1000)):
            await add_sale(db, "RP_T1", 2025, m, d, amt, area=84.97, floor=5)
    await add_sale(db, "RP_T1", 2025, 6, 25, 80000, area=59.0, floor=3)
    for m in (1, 2, 3, 4, 5, 6):
        for i, dep in enumerate((50000, 51000, 52000)):
            await add_rent(db, "RP_T1", 2025, m, 3 + i, dep + m * 500, area=84.97, seq=f"s{m}{i}")
    await add_rent(db, "RP_T1", 2025, 6, 9, 5000, rent=120, area=84.97, seq="w1")


def _by_id(rep):
    return {b["id"]: b for b in rep["blocks"]}


# --- 블록 생성 -----------------------------------------------------------------------


async def test_sale_blocks_have_fixed_structure_and_correct_numbers(db_session):
    ctx = await _ctx(db_session)
    await _seed(db_session)
    r = await internal_data.get_sale_data(ctx, "2025-01", "2025-06")
    rep = report.build_report([("get_sale_data", {}, r)])
    blocks = _by_id(rep)
    assert rep["version"] == 2
    stats = blocks["sale-stats"]["items"]
    assert [i["label"] for i in stats] == ["기간 중위 거래가", "기간 내 변화", "월평균 거래량", "최고가 / 최저가"]
    assert stats[0]["format"] == "won" and stats[0]["badge"] == "면적 혼합"  # 59㎡ 거래가 섞여 있다
    # 1월 중위 102,000 -> 6월 중위 106,500(59㎡ 80,000 거래가 섞인 4건) = +4.4%
    assert stats[1]["value"] == 4.4 and stats[1]["tone"] == "up"
    assert stats[2]["value"] == 3.2  # 19건 / 6개월
    chart = blocks["sale-trend"]
    assert chart["type"] == "chart" and [s["key"] for s in chart["series"]] == ["median", "volume"]
    assert chart["y_axes"] == {"left": {"format": "won"}, "right": {"format": "count"}}
    # 면적이 2종뿐인 요약 표는 행이 3개 미만이라 만들지 않는다(카드의 '면적 혼합' 배지로 충분)
    # 가격 흐름 질문이므로 거래 내역 표는 논점이 아니라 숨긴다
    assert "sale-by-area" not in blocks and "sale-recent" not in blocks
    assert "sale-recent" in _by_id(report.build_report([("get_sale_data", {}, r)], "최근 실거래 내역 보여줘"))
    # 내부용 필드는 응답에 노출하지 않는다
    assert all("data_key" not in b and "order" not in b for b in rep["blocks"])


async def test_rent_blocks_for_jeonse_and_wolse(db_session):
    ctx = await _ctx(db_session)
    await _seed(db_session)
    j = await internal_data.get_rent_data(ctx, "전세", "2025-01", "2025-06", 84.97)
    jb = _by_id(report.build_report([("get_rent_data", {}, j)]))
    assert [s["key"] for s in jb["jeonse-trend"]["series"]] == ["deposit", "volume"]
    w = await internal_data.get_rent_data(ctx, "월세", "2025-01", "2025-06", 84.97)
    wb = _by_id(report.build_report([("get_rent_data", {}, w)]))
    assert "wolse-stats" in wb
    assert "wolse-trend" not in wb  # 월세는 달이 1개뿐이라 추이 차트를 만들지 않는다


async def test_overlay_blocks_only_when_both_data_exist(db_session):
    ctx = await _ctx(db_session)
    await _seed(db_session)
    sale = await internal_data.get_sale_data(ctx, "2025-01", "2025-06", 84.97)
    jeonse = await internal_data.get_rent_data(ctx, "전세", "2025-01", "2025-06", 84.97)
    econ = {
        "status": "ok", "indicator": "base_rate", "name": "한국은행 기준금리", "unit": "%", "period": {"from": "2025-01", "to": "2025-06"},
        "series": [{"month": f"2025-0{m}", "value": 3.0 + m * 0.1} for m in range(1, 7)],
        "summary": {"start_value": 3.1, "end_value": 3.6, "change_pt": 0.5, "min": 3.1, "max": 3.6, "avg": 3.35},
        "changes": [], "previous_period": None, "notes": [],
    }
    only_sale = _by_id(report.build_report([("get_sale_data", {}, sale)]))
    assert "overlay-rate-price" not in only_sale and "overlay-jeonse-ratio" not in only_sale
    both = _by_id(report.build_report([("get_sale_data", {}, sale), ("get_economic_data", {}, econ), ("get_rent_data", {}, jeonse)]))
    assert both["overlay-rate-price"]["y_axes"]["right"]["format"] == "rate"
    assert "원인이라고 단정할 수 없습니다" in both["overlay-rate-price"]["footnote"]
    ratio = both["overlay-jeonse-ratio"]["series"][0]["points"]
    assert len(ratio) == 6 and 45 < ratio[0]["y"] < 55
    assert len([b for b in both.values() if b["type"] != "notes"]) <= report.MAX_BLOCKS


def test_small_charts_and_tables_are_dropped():
    pts = lambda n: [{"x": f"2025-{i:02d}", "y": 1, "low": False, "count": 1} for i in range(1, n + 1)]
    mk_chart = lambda bid, n: {"id": bid, "type": "chart", "title": "t", "purpose": "p", "width": "full", "data_key": bid, "coverage": n, "order": 40, "series": [{"points": pts(n)}]}
    mk_table = lambda bid, n: {"id": bid, "type": "table", "title": "t", "purpose": "p", "width": "full", "data_key": bid, "coverage": n, "order": 60}
    original = report._BUILDERS["get_sale_data"]
    report._BUILDERS["get_sale_data"] = lambda r: [mk_chart("c5", 5), mk_chart("c6", 6), mk_table("t2", 2), mk_table("t3", 3)]
    try:
        ids = [b["id"] for b in report.build_report([("get_sale_data", {}, {})])["blocks"]]
    finally:
        report._BUILDERS["get_sale_data"] = original
    assert ids == ["c6", "t3"]


def test_dedupe_keeps_wider_range_and_keeps_different_purposes():
    mk = lambda key, cov, bid: {"id": bid, "type": "chart", "data_key": key, "coverage": cov, "order": 40}
    out = report.dedupe([mk("chart:econ:base_rate", 12, "a"), mk("chart:econ:base_rate", 36, "b"), mk("chart:sale", 5, "c")])
    assert [b["id"] for b in out] == ["b", "c"]
    # 같은 가격 데이터라도 목적이 다른 블록(요약 카드 vs 추이 차트)은 data_key가 달라 모두 유지된다
    assert report.dedupe([{"id": "s", "data_key": "stats:sale", "coverage": 0}, {"id": "c", "data_key": "chart:sale:monthly", "coverage": 5}]).__len__() == 2


def test_build_report_caps_blocks_but_keeps_notes_and_returns_none_when_empty():
    assert report.build_report([]) is None
    assert report.build_report([("search_news", {}, {"status": "ok", "items": [], "notes": ["x"]})]) is None
    many = [{"id": f"b{i}", "type": "stats", "title": "t", "purpose": "p", "width": "full", "data_key": f"k{i}", "coverage": 10 + i, "order": 40 + i} for i in range(15)]
    original = report._BUILDERS["get_sale_data"]
    report._BUILDERS["get_sale_data"] = lambda r: many
    try:
        rep = report.build_report([("get_sale_data", {}, {"notes": ["한계 하나"]})])
    finally:
        report._BUILDERS["get_sale_data"] = original
    ids = [b["id"] for b in rep["blocks"]]
    assert len(ids) == report.MAX_BLOCKS + 1 and ids[-1] == "notes" and ids[0] == "b0" and "b6" not in ids


# --- 보충 조회 -------------------------------------------------------------------------


def test_classify_and_periods():
    c = classify("최근 금리가 매매가에 영향을 줬어?")
    assert c["sale"] and c["rate"] and not c["rent"]
    assert classify("전세 가격이 얼마나 올랐어?")["rent"] and not classify("전세 가격이 얼마나 올랐어?")["sale"]
    assert classify("주택담보대출 금리 알려줘")["mortgage_rate"]
    assert question_years("21년 10월 ~ 22년 11월에 하락한 이유") == (2021, 2022)
    assert question_years("2023.06.28에 샀어") == (2023, 2023)
    assert default_period("아무거나", [], date(2026, 12, 16)) == ("2026-01", "2026-12")
    assert default_period("21년~22년", [], date(2026, 12, 16)) == ("2021-01", "2022-12")
    assert default_period("x", [{"from": "2025-03-01", "to": "2025-09-30"}], date(2026, 12, 16)) == ("2025-03", "2025-09")


def test_missing_calls_only_for_untried_core_tools():
    sale = ("get_sale_data", {"date_from": "2025", "date_to": "2025"}, {"period": {"from": "2025-01-01", "to": "2025-12-31"}})
    got = missing_calls("금리가 매매가에 영향을 줬어?", [sale], [(sale[0], sale[1])], date(2026, 12, 1))
    assert got == [("get_economic_data", {"indicator": "base_rate", "date_from": "2025-01", "date_to": "2025-12"})]
    # 이미 시도했다가 실패한 Tool은 다시 부르지 않는다
    assert missing_calls("금리 알려줘", [], [("get_economic_data", {"indicator": "base_rate"})], date(2026, 12, 1)) == []
    # 기간 비교 통계는 월별 시계열이 없어 가격 요구를 충족하지 못한다 -> 시계열 Tool을 보충한다
    stat_only = [("get_price_statistics", {"deal_type": "매매"})]
    assert missing_calls("매매가가 올랐어?", [], stat_only, date(2026, 12, 1))[0][0] == "get_sale_data"
    # 매수 평가는 analyze_purchase가 가격·전세를 모두 다루므로 가격/전세 보충을 하지 않는다
    assert missing_calls("샀는데 전세 가격과 매매가는?", [], [("analyze_purchase", {})], date(2026, 12, 1)) == []


@pytest.fixture
def stub_ecos(monkeypatch):
    calls = []

    async def fake(stat_code, cycle, start, end, item_code):
        calls.append((start, end))
        return {"ok": True, "rows": [{"TIME": f"2025{m:02d}", "DATA_VALUE": str(3 + m * 0.1)} for m in range(1, 13)]}

    monkeypatch.setattr(external_tools.ecos_service, "get_statistic", fake)
    return calls


async def test_agent_supplements_missing_rate_and_reports_it(db_session, stub_ecos):
    ctx = await _ctx(db_session)
    await _seed(db_session)
    llm = FakeLLM([[call("get_sale_data", {"date_from": "2025-01", "date_to": "2025-06"})]], final=final_answer())
    result = await AnalysisAgent(llm, ctx, complex_id="RP_T1").run("금리가 매매가에 어떤 영향을 줬어?")
    assert result.supplemented == ["get_economic_data"]
    assert [r.name for r in result.tool_runs] == ["get_sale_data", "get_economic_data"]
    assert "코드가 보충 조회" in result.tool_runs[1].note
    assert result.followup_calls == 0  # 후속 조사 횟수에 산입하지 않는다
    ids = {b["id"] for b in result.report["blocks"]}
    assert {"sale-trend", "overlay-rate-price"} <= ids and "econ-base_rate-chart" not in ids  # 겹침 차트가 금리 선을 포함하므로 중복 차트는 만들지 않는다


async def test_agent_does_not_supplement_when_no_tool_was_used(db_session, stub_ecos):
    ctx = await _ctx(db_session)
    llm = FakeLLM([], final=final_answer(clarification_question="어느 기간을 보시겠어요?"))
    result = await AnalysisAgent(llm, ctx, complex_id="RP_T1").run("금리랑 가격 알려줘")
    assert result.supplemented == [] and result.tool_runs == [] and result.report is None and stub_ecos == []


async def test_report_payload_is_json_serializable_and_small(db_session, stub_ecos):
    ctx = await _ctx(db_session)
    await _seed(db_session)
    llm = FakeLLM([[call("get_sale_data", {"date_from": "2025-01", "date_to": "2025-06"}, "c1"),
                    call("get_rent_data", {"rent_type": "전세", "date_from": "2025-01", "date_to": "2025-06"}, "c2")]])
    result = await AnalysisAgent(llm, ctx, complex_id="RP_T1").run("매매가와 전세가 흐름, 금리도 알려줘")
    text = json.dumps(result.report, ensure_ascii=False)
    assert len(text) < 30000


async def test_agent_supplements_when_llm_used_no_tool_and_did_not_ask(db_session, stub_ecos):
    ctx = await _ctx(db_session)
    await _seed(db_session)

    class TwoStep(FakeLLM):
        """처음엔 Tool도 쓰지 않고 되묻지도 않는 답을, Tool 자료가 생긴 뒤에는 정상 답을 한다."""

        def with_structured_output(self, schema):
            outer = self
            base = super().with_structured_output(schema)

            class S:
                async def ainvoke(self, messages):
                    outer.final_calls += 1
                    text = messages[-1].content
                    return final_answer(summary="자료 부족") if "get_rent_data" not in text else final_answer(summary="전세 추이 정상 답변")

            return S()

    llm = TwoStep([])
    result = await AnalysisAgent(llm, ctx, complex_id="RP_T1").run("2025년 전세 가격 추이를 알려줘")
    assert result.supplemented == ["get_rent_data"] and result.answer.summary == "전세 추이 정상 답변"
    assert "jeonse-trend" in {b["id"] for b in result.report["blocks"]}


def test_focus_follows_tools_and_question_keywords():
    sale = ("get_sale_data", {}, {})
    assert report.focus_of([sale], "") == {"price_trend"}
    assert "rate_impact" in report.focus_of([sale], "금리가 영향을 줬어?")
    purchase = ("analyze_purchase", {}, {"inputs": {"jeonse_deposit": 50000}})
    assert report.focus_of([purchase, sale], "") == {"return_summary", "price_trend", "risk", "jeonse_gap"}
    no_gap = ("analyze_purchase", {}, {"inputs": {"jeonse_deposit": None}})
    assert "jeonse_gap" not in report.focus_of([no_gap], "")


def test_select_blocks_prefers_focus_hides_unrelated_and_keeps_significant_aux():
    mk = lambda bid, typ, tags, order, sig=False: {"id": bid, "type": typ, "evidence": tags, "significant": sig, "order": order}
    blocks = [
        mk("core", "stats", ["return_summary", "price_trend"], 10),
        mk("trend", "chart", ["price_trend"], 12),
        mk("sale-trend", "chart", ["price_trend"], 40),  # 같은 근거·같은 형태: 먼저 고른 trend가 차지한다
        mk("nearby", "table", ["transaction_detail"], 13, sig=False),  # 논점도 아니고 유의하지도 않음
        mk("district", "chart", ["comparison"], 14, sig=True),  # 논점은 아니지만 유의함
        mk("rate", "chart", ["rate_impact"], 30, sig=False),
    ]
    ids = lambda f: [b["id"] for b in report.select_blocks(blocks, f)]
    assert ids({"return_summary", "price_trend"}) == ["core", "trend", "district"]
    assert ids({"return_summary", "price_trend", "rate_impact", "transaction_detail"}) == ["core", "trend", "nearby", "district", "rate"]
