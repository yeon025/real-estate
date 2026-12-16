from datetime import date

from app.analysis import stats


def test_summarize_empty_and_basic():
    assert stats.summarize([])["count"] == 0
    s = stats.summarize([100, 200, 600])
    assert (s["count"], s["avg"], s["median"], s["min"], s["max"]) == (3, 300.0, 200, 100, 600)


def test_pct_change_handles_zero_and_none():
    assert stats.pct_change(100, 110) == 10.0
    assert stats.pct_change(0, 10) is None
    assert stats.pct_change(None, 10) is None


def test_monthly_series_flags_low_sample():
    recs = [{"date": date(2025, 1, d), "amount": 1000 + d} for d in (1, 2, 3)] + [{"date": date(2025, 2, 1), "amount": 900}]
    series = stats.monthly_series(recs, "amount")
    assert [s["month"] for s in series] == ["2025-01", "2025-02"]
    assert series[0]["low_sample"] is False and series[1]["low_sample"] is True


def test_sample_notes_warn_on_insufficient_data():
    assert "없습니다" in stats.sample_notes(0, [])[0]
    assert "부족" in stats.sample_notes(2, [])[0]


def test_area_breakdown_requires_enough_samples_for_change():
    recs = [{"date": date(2025, 1, i + 1), "amount": 100 + i, "area": 84.97} for i in range(8)]
    out = stats.area_breakdown(recs, "amount")
    assert out[0]["half_to_half_change_pct"] is not None
    few = stats.area_breakdown(recs[:4], "amount")
    assert few[0]["half_to_half_change_pct"] is None


def test_previous_period_same_length():
    assert stats.previous_period(date(2025, 1, 1), date(2025, 12, 31)) == (date(2024, 1, 1), date(2024, 12, 31))


def test_previous_period_non_month_aligned_uses_days():
    assert stats.previous_period(date(2025, 3, 10), date(2025, 3, 19)) == (date(2025, 2, 28), date(2025, 3, 9))
