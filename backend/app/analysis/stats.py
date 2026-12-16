"""분석 Tool이 쓰는 순수 통계 함수. DB/네트워크에 의존하지 않아 단위 테스트가 쉽다.
모든 통계는 LLM이 아니라 여기(Python)에서 계산한다."""

import calendar
from collections import defaultdict
from datetime import date
from statistics import mean, median

from app.analysis.money import format_manwon

# 이 개수 미만인 집계 구간은 '표본 부족'으로 표시한다. 단순 평균만으로 가격 변동을 단정하지 않기 위한 기준.
MIN_SAMPLE = 3


def summarize(values: list[int | float]) -> dict:
    if not values:
        return {"count": 0, "avg": None, "median": None, "min": None, "max": None}
    return {
        "count": len(values),
        "avg": round(mean(values), 1),
        "median": round(median(values), 1),
        "min": min(values),
        "max": max(values),
    }


def pct_change(old: float | None, new: float | None) -> float | None:
    if old in (None, 0) or new is None:
        return None
    return round((new - old) / old * 100, 1)


def month_key(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def monthly_series(records: list[dict], value_key: str) -> list[dict]:
    """records: [{"date": date, value_key: number, ...}]. 월별 거래량/평균/중위/최소/최대. 거래가 없는 달은 생략한다."""
    buckets: dict[str, list[float]] = defaultdict(list)
    for r in records:
        if r.get(value_key) is not None:
            buckets[month_key(r["date"])].append(r[value_key])
    series = []
    for key in sorted(buckets):
        s = summarize(buckets[key])
        s["month"] = key
        s["low_sample"] = s["count"] < MIN_SAMPLE
        series.append(s)
    return series


def area_breakdown(records: list[dict], value_key: str) -> list[dict]:
    """전용면적별 요약. 면적이 다르면 가격 수준이 달라 섞어서 비교하면 안 되므로 따로 보여준다.
    기간 앞쪽 절반과 뒤쪽 절반의 중위값 변화율도 함께 계산한다(양쪽 모두 표본이 충분할 때만)."""
    by_area: dict[float, list[dict]] = defaultdict(list)
    for r in records:
        if r.get("area") is not None and r.get(value_key) is not None:
            by_area[round(float(r["area"]), 2)].append(r)
    result = []
    for area in sorted(by_area):
        rows = sorted(by_area[area], key=lambda r: r["date"])
        entry = {"area": area, **summarize([r[value_key] for r in rows])}
        entry["median_text"] = format_manwon(entry["median"])
        half = len(rows) // 2
        first, second = rows[:half], rows[half:]
        if len(first) >= MIN_SAMPLE and len(second) >= MIN_SAMPLE:
            m1 = median([r[value_key] for r in first])
            m2 = median([r[value_key] for r in second])
            entry["first_half_median"] = round(m1, 1)
            entry["second_half_median"] = round(m2, 1)
            # 단위 없는 큰 숫자(140000.0)를 모델이 자릿수를 빠뜨려 읽는 일을 막기 위해 표기를 함께 준다(만원 단위 값 전용)
            entry["first_half_median_text"] = format_manwon(m1)
            entry["second_half_median_text"] = format_manwon(m2)
            entry["half_to_half_change_pct"] = pct_change(m1, m2)
        else:
            entry["half_to_half_change_pct"] = None
        result.append(entry)
    return result


def sample_notes(count: int, series: list[dict]) -> list[str]:
    """LLM과 사용자에게 그대로 전달할 데이터 신뢰도 경고."""
    notes = []
    if count == 0:
        notes.append("해당 조건의 거래가 없습니다.")
    elif count < MIN_SAMPLE:
        notes.append(f"거래 표본이 {count}건뿐이라 가격 변동을 해석하기에 부족합니다.")
    low = [s["month"] for s in series if s["low_sample"]]
    if series and len(low) == len(series) and count >= MIN_SAMPLE:
        notes.append(f"월별 거래가 모두 {MIN_SAMPLE}건 미만이라 월별 평균은 개별 거래의 영향이 큽니다.")
    elif low:
        notes.append(f"{len(low)}개 월은 거래가 {MIN_SAMPLE}건 미만(low_sample)이라 평균을 신뢰하기 어렵습니다.")
    return notes


def previous_period(start: date, end: date) -> tuple[date, date]:
    """같은 길이의 직전 기간. 예) 2025-01-01~2025-12-31 -> 2024-01-01~2024-12-31.
    기간이 월 경계(1일~말일)에 맞으면 '월 수'로, 아니면 '일 수'로 맞춘다(윤년 때문에 하루씩 어긋나는 것을 막는다)."""
    prev_end = date.fromordinal(start.toordinal() - 1)
    last_day = calendar.monthrange(end.year, end.month)[1]
    if start.day == 1 and end.day == last_day:
        n_months = (end.year - start.year) * 12 + (end.month - start.month) + 1
        total = start.year * 12 + (start.month - 1) - n_months
        return date(total // 12, total % 12 + 1, 1), prev_end
    length = (end - start).days + 1
    return date.fromordinal(prev_end.toordinal() - length + 1), prev_end
