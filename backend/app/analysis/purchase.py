"""매수 평가(analyze_purchase)의 계산 로직. DB/네트워크에 의존하지 않는 순수 함수라 단위 테스트가 쉽다.
모든 수치(백분위, 상승률, 수익률, 낙폭 등)는 LLM이 아니라 여기(Python)에서 계산한다.

records: [{"date": date, "amount": 만원, "area": float|None, "floor": int|None}]  (매매)
         [{"date": date, "deposit": 만원, "rent": 만원, ...}]                         (전월세)
금액 단위는 모두 만원."""

import calendar
from datetime import date, timedelta
from statistics import median, stdev

from app.analysis import stats
from app.analysis.money import format_manwon as won

MIN_SAMPLE = stats.MIN_SAMPLE
NEAR_WINDOWS = (90, 180, 365)  # 매수일 전후 비교 창(일). 표본이 부족하면 한 단계씩 넓힌다.
NEAR_ENOUGH = 5
RECENT_WINDOWS = (92, 183, 365)  # 현재 시세 기준 창(일, 약 3/6/12개월). 거래가 드문 단지는 넓은 창까지 쓰고 신뢰도를 표시한다
FLOOR_BANDS = ((1, 5), (6, 10), (11, 15), (16, 20), (21, 999))
MAX_NEARBY_ROWS = 12
MAX_MONTHLY_ROWS = 48
MAX_PRICE_MOVES = 3


def shift_months(d: date, n: int) -> date:
    total = d.year * 12 + (d.month - 1) + n
    y, m = divmod(total, 12)
    return date(y, m + 1, min(d.day, calendar.monthrange(y, m + 1)[1]))


def floor_band(floor: int | None) -> str | None:
    if floor is None or floor < 1:
        return None
    for lo, hi in FLOOR_BANDS:
        if lo <= floor <= hi:
            return f"{lo}층 이상" if hi == 999 else f"{lo}~{hi}층"
    return None


def quarter_key(d: date) -> str:
    return f"{d.year}Q{(d.month - 1) // 3 + 1}"


def period_key(d: date, months: int) -> str:
    """집계 단위 키. 3=분기(2023Q2), 6=반기(2023H1), 12=연(2023)."""
    if months == 3:
        return quarter_key(d)
    if months == 6:
        return f"{d.year}H{1 if d.month <= 6 else 2}"
    return str(d.year)


def _period_start_month(key: str) -> str:
    if "Q" in key:
        y, q = key.split("Q")
        return f"{y}-{(int(q) - 1) * 3 + 1:02d}"
    if "H" in key:
        y, h = key.split("H")
        return f"{y}-{'01' if h == '1' else '07'}"
    return f"{key}-01"


def _window_months(days: int) -> int:
    return {92: 3, 183: 6}.get(days, 12)


def _med(values: list[float]) -> float | None:
    return round(median(values), 1) if values else None


def _med_if_enough(values: list[float]) -> float | None:
    return _med(values) if len(values) >= MIN_SAMPLE else None


# --- 1. 매수 시점·가격 적정성 -------------------------------------------------


def find_purchase_trade(records: list[dict], purchase_date: date, price: int, floor: int | None) -> dict | None:
    """사용자가 말한 거래가 실거래 DB에 실제로 있는지 찾는다(계약일+금액(+층) 일치)."""
    for r in records:
        if r["date"] == purchase_date and r["amount"] == price and (floor is None or r["floor"] == floor):
            return r
    return None


def purchase_context(records: list[dict], purchase_date: date, price: int, floor: int | None, own: dict | None) -> tuple[dict, list[str]]:
    notes: list[str] = []
    others = [r for r in records if r is not own]
    near: list[dict] = []
    window = NEAR_WINDOWS[0]
    for window in NEAR_WINDOWS:
        near = [r for r in others if abs((r["date"] - purchase_date).days) <= window]
        if len(near) >= NEAR_ENOUGH:
            break
    if window != NEAR_WINDOWS[0]:
        notes.append(f"매수일 전후 {NEAR_WINDOWS[0]}일 거래가 적어 비교 기간을 ±{window}일로 넓혔습니다.")

    amounts = [r["amount"] for r in near]
    enough = len(near) >= MIN_SAMPLE
    if not enough:
        notes.append(f"매수일 전후 ±{window}일 같은 면적 거래가 {len(near)}건뿐이라 가격 적정성 비교의 신뢰도가 낮습니다.")
    med = _med(amounts) if enough else None

    before = [r["amount"] for r in near if r["date"] <= purchase_date]
    after = [r["amount"] for r in near if r["date"] > purchase_date]

    used_floor = floor if floor is not None else (own["floor"] if own else None)
    band = floor_band(used_floor)
    band_amounts = [r["amount"] for r in near if band and floor_band(r["floor"]) == band]
    band_med = _med_if_enough(band_amounts)
    if band and band_med is None:
        notes.append(f"같은 층 구간({band}) 거래가 {len(band_amounts)}건뿐이라 층 구간별 비교를 하지 못했습니다(층 보정 불가).")
    if used_floor is None:
        notes.append("매수한 층을 알 수 없어 층 구간 비교를 하지 못했습니다.")

    nearest = sorted(near, key=lambda r: (abs((r["date"] - purchase_date).days), r["date"]))[:MAX_NEARBY_ROWS]
    rows = [
        {
            "date": r["date"].isoformat(),
            "floor": r["floor"],
            "floor_band": floor_band(r["floor"]),
            "amount": r["amount"],
            "diff_vs_purchase_pct": stats.pct_change(price, r["amount"]),
        }
        for r in sorted(nearest, key=lambda r: r["date"])
    ]
    result = {
        "window_days": window,
        "count": len(near),
        "median": med,
        "price_vs_median_pct": stats.pct_change(med, price) if med else None,
        "price_rank_pct": round(sum(1 for a in amounts if a <= price) / len(amounts) * 100) if enough else None,
        "before": {"count": len(before), "median": _med_if_enough(before)},
        "after": {"count": len(after), "median": _med_if_enough(after)},
        "floor": {
            "floor": used_floor,
            "band": band,
            "same_band_count": len(band_amounts),
            "same_band_median": band_med,
            "price_vs_same_band_median_pct": stats.pct_change(band_med, price) if band_med else None,
        },
        "nearby_transactions": rows,
    }
    return result, notes


# --- 2. 매수 이후 추세 ---------------------------------------------------------


def reference_price(records: list[dict], asof: date, band: str | None) -> dict | None:
    """'현재 추정 가격'. 최근 거래의 중위값이며 그 매수 세대의 실제 시세가 아니다. 어떤 기준으로 구했는지 함께 돌려준다."""
    candidates = []
    if band:
        candidates += [(d, True) for d in RECENT_WINDOWS]
    candidates += [(d, False) for d in RECENT_WINDOWS]
    for days, band_only in candidates:
        recent = [r for r in records if asof - timedelta(days=days) <= r["date"] <= asof]
        if band_only:
            recent = [r for r in recent if floor_band(r["floor"]) == band]
        if len(recent) >= MIN_SAMPLE:
            months = _window_months(days)
            basis = (
                f"같은 면적·같은 층 구간({band}) 최근 {months}개월 거래 중위값"
                if band_only
                else f"같은 면적 전체 층 최근 {months}개월 거래 중위값(층 보정 없음)"
            )
            return {
                "price": _med([r["amount"] for r in recent]),
                "count": len(recent),
                "window_months": months,
                "basis": basis,
                "floor_adjusted": band_only,
                "low_confidence": months >= 12 or len(recent) < 5,
            }
    return None


def after_purchase(records: list[dict], purchase_date: date, asof: date, price: int, band: str | None) -> tuple[dict, list[str]]:
    notes: list[str] = []
    after = [r for r in records if r["date"] > purchase_date]
    monthly = stats.monthly_series(after, "amount")
    gran = choose_granularity(after)
    periodic = period_series(after, gran)
    sufficient = [m for m in periodic if not m["low_sample"]]
    ref = reference_price(records, asof, band)
    if ref is None:
        notes.append("최근 거래 표본이 부족해 현재 추정 가격을 계산하지 못했습니다.")
    else:
        if not ref["floor_adjusted"]:
            notes.append("현재 추정 가격은 층 보정 없이 같은 면적 전체 층의 중위값이라, 매수한 세대의 실제 시세와 다를 수 있습니다.")
        if ref["low_confidence"]:
            notes.append(f"현재 추정 가격은 최근 {ref['window_months']}개월 {ref['count']}건 기준이라 거래가 드물어 신뢰도가 낮습니다.")

    before_12m = [r for r in records if shift_months(purchase_date, -12) <= r["date"] < purchase_date]
    months_after = (asof - purchase_date).days / 30.44
    volume = {"avg_monthly_before_12m": None, "avg_monthly_after": None, "change_pct": None}
    if before_12m and months_after >= 3:
        b, a = len(before_12m) / 12, len(after) / months_after
        volume = {"avg_monthly_before_12m": round(b, 2), "avg_monthly_after": round(a, 2), "change_pct": stats.pct_change(b, a)}
    elif months_after < 3:
        notes.append("매수 후 경과 기간이 3개월 미만이라 거래량 변화를 비교하지 않았습니다.")

    peak = max(sufficient, key=lambda m: m["median"]) if sufficient else None
    if not sufficient:
        notes.append("매수 이후 기간별(분기/반기/연) 표본이 충분한 구간이 없어 고점·저점 비교를 하지 못했습니다.")
    latest = sorted(after, key=lambda r: r["date"], reverse=True)[:5]
    result = {
        "monthly": [
            {"month": m["month"], "count": m["count"], "median": m["median"], "low_sample": m["low_sample"]}
            for m in monthly[-MAX_MONTHLY_ROWS:]
        ],
        "periodic": {"granularity": _gran_label(gran), "series": periodic},
        "reference": ref,
        "price_change": (ref["price"] - price) if ref else None,
        "price_change_pct": stats.pct_change(price, ref["price"]) if ref else None,
        "volume": volume,
        "peak_period": {"period": peak["period"], "median": peak["median"], "count": peak["count"]} if peak else None,
        "latest_transactions": [
            {"date": r["date"].isoformat(), "floor": r["floor"], "amount": r["amount"]} for r in latest
        ],
    }
    return result, notes


def _gran_label(months: int) -> str:
    return {3: "분기", 6: "반기", 12: "연"}[months]


def period_series(records: list[dict], months: int, key: str = "amount") -> list[dict]:
    buckets: dict[str, list[float]] = {}
    for r in records:
        if r.get(key) is not None:
            buckets.setdefault(period_key(r["date"], months), []).append(r[key])
    out = []
    for k in sorted(buckets):
        vals = buckets[k]
        out.append({"period": k, "start_month": _period_start_month(k), "count": len(vals), "median": _med(vals), "low_sample": len(vals) < MIN_SAMPLE})
    return out


def quarterly_series(records: list[dict], key: str = "amount") -> list[dict]:
    return [{**p, "quarter": p["period"]} for p in period_series(records, 3, key)]


def choose_granularity(records: list[dict]) -> int:
    """표본이 충분한(>=MIN_SAMPLE) 구간이 4개 이상 나오는 가장 세밀한 단위(분기 -> 반기 -> 연). 없으면 가장 많이 나오는 단위."""
    best, best_n = 12, -1
    for months in (3, 6, 12):
        n = sum(1 for p in period_series(records, months) if not p["low_sample"])
        if n >= 4:
            return months
        if n > best_n:
            best, best_n = months, n
    return best


def price_moves(records: list[dict]) -> dict:
    """표본이 충분한 구간끼리 비교해 가격이 크게 움직인 시기를 찾는다. 원인 조사(뉴스/정책/금리)를 어느 시점으로 할지 정하는 데 쓴다."""
    gran = choose_granularity(records)
    q = [s for s in period_series(records, gran) if not s["low_sample"]]
    moves = []
    for prev, cur in zip(q, q[1:]):
        pct = stats.pct_change(prev["median"], cur["median"])
        if pct is not None:
            moves.append(
                {
                    "from_period": prev["period"],
                    "to_period": cur["period"],
                    "change_pct": pct,
                    "from_median": prev["median"],
                    "to_median": cur["median"],
                    "around_date_hint": cur["start_month"],
                }
            )
    moves.sort(key=lambda m: abs(m["change_pct"]), reverse=True)
    return {"granularity": _gran_label(gran), "moves": moves[:MAX_PRICE_MOVES], "sufficient_periods": len(q)}


# --- 3. 전세·월세 ------------------------------------------------------------


def _near_values(records: list[dict], key: str, center: date) -> tuple[list[float], int]:
    vals: list[float] = []
    window = NEAR_WINDOWS[0]
    for window in NEAR_WINDOWS:
        vals = [r[key] for r in records if abs((r["date"] - center).days) <= window]
        if len(vals) >= MIN_SAMPLE:
            break
    return vals, window


def _recent_values(records: list[dict], key: str, asof: date) -> tuple[list[float], int]:
    vals: list[float] = []
    window = RECENT_WINDOWS[0]
    for window in RECENT_WINDOWS:
        vals = [r[key] for r in records if asof - timedelta(days=window) <= r["date"] <= asof]
        if len(vals) >= MIN_SAMPLE:
            break
    return vals, window


def _near_recent(records: list[dict], key: str, purchase_date: date, asof: date) -> dict:
    near, nw = _near_values(records, key, purchase_date)
    recent, rw = _recent_values(records, key, asof)
    near_med, recent_med = _med_if_enough(near), _med_if_enough(recent)
    return {
        "near_purchase": {"count": len(near), "median": near_med, "window_days": nw},
        "recent": {"count": len(recent), "median": recent_med, "window_days": rw},
        "change_pct": stats.pct_change(near_med, recent_med),
    }


def rent_context(
    jeonse: list[dict],
    wolse: list[dict],
    purchase_date: date,
    asof: date,
    deposit: int | None,
    sale_median_near: float | None,
    ref_price: float | None,
) -> tuple[dict, list[str]]:
    notes: list[str] = []
    j = _near_recent(jeonse, "deposit", purchase_date, asof)
    near_med, recent_med = j["near_purchase"]["median"], j["recent"]["median"]
    j["market_ratio_at_purchase_pct"] = round(near_med / sale_median_near * 100, 1) if near_med and sale_median_near else None
    j["market_ratio_recent_pct"] = round(recent_med / ref_price * 100, 1) if recent_med and ref_price else None
    j["deposit_vs_market_at_purchase_pct"] = stats.pct_change(near_med, deposit) if deposit is not None and near_med else None
    j["recent_market_minus_deposit"] = round(recent_med - deposit, 1) if deposit is not None and recent_med is not None else None
    if recent_med is None:
        notes.append("최근 전세 거래 표본이 부족해 현재 전세 시세를 확인하지 못했습니다.")
    w_dep = _near_recent(wolse, "deposit", purchase_date, asof)
    w_rent = _near_recent(wolse, "rent", purchase_date, asof)
    # 월세는 보증금 규모에 따라 월세금이 크게 달라져 중위값 변화율이 왜곡되므로 변화율은 내지 않는다.
    w_dep["change_pct"] = w_rent["change_pct"] = None
    notes.append("월세는 보증금 규모에 따라 월세금이 크게 달라 변화율을 계산하지 않고 중위값만 제공합니다.")
    return {"jeonse": j, "wolse": {"deposit": w_dep, "monthly_rent": w_rent}, "note_floor": "전월세는 층 구분 없이 같은 면적 전체를 비교했습니다."}, notes


# --- 4. 투자 성과 ------------------------------------------------------------


def performance(price: int, deposit: int | None, extra_costs: int | None, ref_price: float | None, years: float) -> tuple[dict, list[str]]:
    notes: list[str] = []
    extra = extra_costs or 0
    out: dict = {
        "purchase_price": price,
        "reference_price": ref_price,
        "price_change": round(ref_price - price, 1) if ref_price is not None else None,
        "price_change_pct": stats.pct_change(price, ref_price),
        "deposit": deposit,
        "jeonse_ratio_at_purchase_pct": round(deposit / price * 100, 1) if deposit is not None else None,
        "extra_costs": extra_costs,
        "invested": None,
        "equity_now": None,
        "profit": None,
        "roi_pct": None,
        "annualized_roi_pct": None,
        "years_held": round(years, 2),
    }
    if extra_costs is None:
        notes.append("취득세·중개보수·등기비용·보유세·양도세는 사용자가 알려주지 않아 제외한 단순 계산입니다.")
    if ref_price is None:
        return out, notes
    if deposit is None:
        notes.append("승계한 전세보증금을 알려주지 않아 투입 자금 대비 수익률은 계산하지 않았습니다(가격 변동만 계산).")
        return out, notes
    invested = price - deposit + extra
    if invested <= 0:
        notes.append("실투자금이 0 이하라 수익률을 계산하지 않았습니다.")
        return out, notes
    equity_now = ref_price - deposit
    profit = equity_now - invested
    out.update(
        {
            "invested": round(invested, 1),
            "equity_now": round(equity_now, 1),
            "profit": round(profit, 1),
            "roi_pct": round(profit / invested * 100, 1),
        }
    )
    if years >= 1 and equity_now > 0:
        out["annualized_roi_pct"] = round(((equity_now / invested) ** (1 / years) - 1) * 100, 1)
    elif years < 1:
        notes.append("보유 기간이 1년 미만이라 연환산 수익률은 계산하지 않았습니다.")
    notes.append("수익률은 매수 당시 전세보증금이 그대로 유지된다는 가정입니다. 전세보증금은 반환해야 할 부채입니다.")
    return out, notes


# --- 5. 위험 지표(과거 데이터만) ----------------------------------------------------


def risk(periodic_after: list[dict], granularity: str, price: int, deposit: int | None, recent_jeonse: float | None) -> tuple[dict, list[str]]:
    notes: list[str] = []
    ok = [m for m in periodic_after if not m["low_sample"]]
    max_dd, dd_month = 0.0, None
    peak = float(price)
    for m in ok:
        peak = max(peak, m["median"])
        dd = (m["median"] / peak - 1) * 100
        if dd < max_dd:
            max_dd, dd_month = dd, m["period"]
    low = min(ok, key=lambda m: m["median"]) if ok else None

    changes = [stats.pct_change(a["median"], b["median"]) for a, b in zip(ok, ok[1:])]
    changes = [c for c in changes if c is not None]
    vol = round(stdev(changes), 1) if len(changes) >= 4 else None
    if vol is None:
        notes.append("표본이 충분한 구간이 적어 가격 변동성은 계산하지 않았습니다.")

    shortfall = None
    if deposit is not None and recent_jeonse is not None:
        shortfall = round(max(0.0, deposit - recent_jeonse), 1)
    result = {
        "max_drawdown_pct": round(max_dd, 1) if ok else None,
        "max_drawdown_period": dd_month,
        "granularity": granularity,
        "lowest_period": {"period": low["period"], "median": low["median"], "vs_purchase_pct": stats.pct_change(price, low["median"])} if low else None,
        "volatility_pct": vol,
        "deposit_shortfall_if_market_below": shortfall,
        "scope": "과거 실거래 기준 지표이며 미래 가격을 예측하지 않습니다. 주변 입주물량 등 공급 변화는 이 도구의 범위 밖입니다.",
    }
    return result, notes


# --- 6. 지역(구) 비교 ----------------------------------------------------------


def district_compare(district: list[dict], complex_records: list[dict], purchase_date: date, asof: date, label: str) -> tuple[dict, list[str]]:
    notes: list[str] = []
    def base_med(records: list[dict]) -> float | None:
        vals, _ = _near_values(records, "amount", purchase_date)
        return _med_if_enough(vals)

    def recent_med(records: list[dict]) -> float | None:
        vals, _ = _recent_values(records, "amount", asof)
        return _med_if_enough(vals)

    d0, d1 = base_med(district), recent_med(district)
    c0, c1 = base_med(complex_records), recent_med(complex_records)
    d_pct, c_pct = stats.pct_change(d0, d1), stats.pct_change(c0, c1)
    if d_pct is None:
        notes.append(f"{label} 같은 면적대 거래 표본이 부족해 지역 비교를 하지 못했습니다.")
    if c_pct is None:
        notes.append("이 단지 같은 면적의 매수 분기/최근 표본이 부족해 단지와 지역의 상대 비교를 하지 못했습니다.")

    dq = {s["quarter"]: s for s in quarterly_series(district)}
    cq = {s["quarter"]: s for s in quarterly_series(complex_records)}
    first = quarter_key(shift_months(purchase_date, -12))
    quarters = [q for q in sorted(set(dq) | set(cq)) if q >= first]
    series = [
        {
            "quarter": q,
            "district_median": dq[q]["median"] if q in dq and not dq[q]["low_sample"] else None,
            "district_count": dq[q]["count"] if q in dq else 0,
            "complex_median": cq[q]["median"] if q in cq and not cq[q]["low_sample"] else None,
            "complex_count": cq[q]["count"] if q in cq else 0,
        }
        for q in quarters
    ]
    result = {
        "scope": f"{label} 전체 아파트 중 전용면적이 비슷한 거래(±3㎡). 서울 전체 추세는 이 도구로 확인할 수 없습니다.",
        "base_basis": "매수일 전후 90~365일 거래 중위값(표본에 따라 창을 넓힘)",
        "district_base_median": d0,
        "district_recent_median": d1,
        "district_change_pct": d_pct,
        "complex_base_median": c0,
        "complex_recent_median": c1,
        "complex_change_pct": c_pct,
        "relative_pp": round(c_pct - d_pct, 1) if c_pct is not None and d_pct is not None else None,
        "quarterly": series,
    }
    return result, notes


# --- 7. 코드가 만드는 근거 문장 ------------------------------------------------------


def _pct(v: float | None) -> str:
    return "-" if v is None else f"{v:+.1f}%"


def build_highlights(r: dict) -> list[str]:
    """계산 결과를 항목별 한국어 문장으로 요약한다. 숫자는 모두 위에서 계산된 값이라 LLM은 이 문장을 그대로 근거로 쓰면 된다."""
    inp, ctx, aft, rent = r["inputs"], r["purchase_context"], r["after_purchase"], r["rent"]
    perf, risk, dist, moves = r["performance"], r["risk"], r["district"], r["price_moves"]
    out: list[str] = []

    if r["purchase_trade_in_db"]["found"]:
        fl = r["purchase_trade_in_db"]["floor"]
        out.append(f"[거래 확인] 입력하신 거래({inp['purchase_date']}, {inp['price_text']}{f', {fl}층' if fl else ''})는 실거래 DB에서 확인됩니다.")
    else:
        out.append(f"[거래 확인] 입력하신 거래({inp['purchase_date']}, {inp['price_text']})와 일치하는 실거래를 DB에서 찾지 못했습니다.")

    if ctx["median"] is not None:
        out.append(
            f"[가격 적정성] 매수일 전후 ±{ctx['window_days']}일 같은 면적 거래 {ctx['count']}건 중 매수가 이하 거래는 {ctx['price_rank_pct']}%이고, "
            f"중위값 {won(ctx['median'])} 대비 매수가는 {_pct(ctx['price_vs_median_pct'])}입니다."
        )
    f = ctx["floor"]
    if f["same_band_median"] is not None:
        out.append(
            f"[층 구간 비교] 같은 층 구간({f['band']}) 거래 {f['same_band_count']}건의 중위값 {won(f['same_band_median'])} 대비 매수가는 {_pct(f['price_vs_same_band_median_pct'])}입니다."
        )
    if ctx["before"]["median"] is not None and ctx["after"]["median"] is not None:
        out.append(f"[전후 비교] 매수 전 거래 중위값 {won(ctx['before']['median'])}, 매수 후 거래 중위값 {won(ctx['after']['median'])}입니다.")

    ref = aft["reference"]
    if ref:
        warn = "층 보정 없음" if not ref["floor_adjusted"] else "같은 층 구간"
        low = ", 거래가 드물어 신뢰도 낮음" if ref["low_confidence"] else ""
        out.append(
            f"[현재 추정가] 최근 {ref['window_months']}개월 같은 면적 거래 {ref['count']}건 중위값 {won(ref['price'])}({warn}{low}). "
            f"매수가 대비 {won(aft['price_change'])}({_pct(aft['price_change_pct'])}) 높은 수준이며, 매수한 세대의 실제 시세는 아닙니다."
        )
    vol = aft["volume"]
    if vol["change_pct"] is not None:
        out.append(f"[거래량] 같은 면적 월평균 거래량이 매수 전 12개월 {vol['avg_monthly_before_12m']}건에서 매수 후 {vol['avg_monthly_after']}건으로 {_pct(vol['change_pct'])} 변했습니다.")

    if perf["roi_pct"] is not None:
        annual = f", 연환산 {_pct(perf['annualized_roi_pct'])}" if perf["annualized_roi_pct"] is not None else ""
        cost = "입력된 추가 비용 반영" if perf["extra_costs"] is not None else "취득세·중개보수·보유세·양도세 제외"
        out.append(
            f"[투자 성과] 실투자금 {won(perf['invested'])}(매수가 {inp['price_text']} - 전세보증금 {inp['jeonse_deposit_text']}) 대비 평가 차익 {won(perf['profit'])}, "
            f"투자금 대비 수익률 {_pct(perf['roi_pct'])}{annual}입니다({cost}). 가격 상승률 {_pct(perf['price_change_pct'])}와는 다른 지표입니다."
        )
    if perf["jeonse_ratio_at_purchase_pct"] is not None:
        out.append(f"[전세가율] 매수가 대비 승계 보증금 비율은 {perf['jeonse_ratio_at_purchase_pct']}%입니다.")

    j = rent["jeonse"]
    if j["recent"]["median"] is not None:
        gap = j["recent_market_minus_deposit"]
        extra = ""
        if gap is not None:
            extra = f" 입력하신 보증금보다 {won(abs(gap))} {'높아' if gap >= 0 else '낮아'}" + (" 반환 자금 부담이 커지지 않은 상태입니다." if gap >= 0 else " 보증금 반환 시 부족분이 생길 수 있습니다.")
        out.append(f"[전세 시세] 같은 면적 전세 중위값은 매수 시점 {won(j['near_purchase']['median'])}에서 최근 {won(j['recent']['median'])}({_pct(j['change_pct'])})입니다.{extra}")
    if j["market_ratio_at_purchase_pct"] is not None and j["market_ratio_recent_pct"] is not None:
        out.append(f"[시장 전세가율] 매수 시점 {j['market_ratio_at_purchase_pct']}%에서 최근 {j['market_ratio_recent_pct']}%입니다.")

    if dist and dist["district_change_pct"] is not None:
        rel = f" 이 단지는 지역보다 {abs(dist['relative_pp'])}%p {'더' if dist['relative_pp'] >= 0 else '덜'} 올랐습니다." if dist["relative_pp"] is not None else ""
        out.append(
            f"[지역 비교] {dist['scope'].split(' 중 ')[0]} 같은 면적대 중위값은 {won(dist['district_base_median'])}에서 {won(dist['district_recent_median'])}({_pct(dist['district_change_pct'])})로 변했고, "
            f"이 단지는 {_pct(dist['complex_change_pct'])}입니다.{rel}"
        )

    if risk["max_drawdown_pct"] is not None:
        out.append(f"[낙폭] 매수 후 {risk['granularity']} 중위값 기준 고점 대비 최대 낙폭은 {_pct(risk['max_drawdown_pct'])}입니다. 매수가 아래로 내려간 구간은 {'없습니다' if not risk['lowest_period'] or risk['lowest_period']['vs_purchase_pct'] >= 0 else risk['lowest_period']['period']}.")
    if moves["moves"]:
        txt = ", ".join(f"{m['from_period']}→{m['to_period']} {_pct(m['change_pct'])}" for m in moves["moves"])
        out.append(f"[가격 변동 구간] {moves['granularity']} 기준 변동이 큰 구간: {txt}.")
    return out


# 매수 평가 결과를 어떻게 답변에 쓸지에 대한 안내. 질문 유형별 지침은 시스템 프롬프트가 아니라 Tool 결과와 함께 전달한다.
ANSWER_GUIDE = {
    "follow_up": "price_moves.moves[]의 around_date_hint 시기로 search_policy(around_date)·search_news를, 금리는 get_economic_data를 추가 조회할 수 있다. 시기가 같다는 이유만으로 원인이라고 단정하지 않는다.",
    "order": "결론(verdict) → 매수 시점(직전 흐름·금리) → 가격 적정성(매수가의 백분위, 같은 층 구간 비교) → 이후 가격·거래량·전월세 흐름 → 수익률(performance) → 위험(전세 반환 차액, 낙폭) → 지역(구) 대비 비교 → 한계.",
    "cite": "숫자는 이 결과의 값만 인용한다. highlights는 코드가 계산한 근거 문장이므로 가능한 한 빠짐없이 반영하고, *_text 필드는 그대로 쓴다. 수익률은 투자금 대비 수익률(roi_pct)과 가격 상승률(price_change_pct)을 구분한다. price_rank_pct는 매수가 이하 거래가 차지하는 비율이다(낮을수록 싸게 산 편).",
    "must_mention": "현재 가격은 최근 거래 중위값 기반 추정이며 매수한 세대의 실제 시세가 아니다(floor_adjusted=false면 층 보정이 없다고 밝힌다). 추가 비용·세금은 사용자가 알려주지 않으면 제외된 단순 계산이다. 서울 전체 추세와 주변 입주물량은 확인하지 못했고 지역 비교는 해당 구까지만이다. purchase_trade_in_db.found가 false면 입력한 거래를 DB에서 찾지 못했다고 밝힌다.",
    "verdict": "긍정적 | 중립 | 부정적 | 판단 유보 중 하나. notes에 표본 부족이 있으면 판단 유보로 한다.",
}
