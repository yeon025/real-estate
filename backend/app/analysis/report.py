"""리포트 블록 생성. 에이전트가 실행한 Tool 결과를 화면용 '블록' 목록으로 바꾼다.

원칙
- 블록의 숫자는 모두 Tool이 코드로 계산한 값이다. LLM은 블록 내용을 정하지 않는다.
- 블록 종류는 4가지뿐이다(stats / chart / table / notes). 새 Tool은 '블록 생성 함수'만 추가하면 된다.
- 같은 데이터(data_key)의 블록은 하나만 남기고(더 넓은 범위를 우선), 분석 목적이 다른 블록은 유지한다.
- 값이 없으면(None) 화면이 '-'로 표시한다. 데이터가 없는 블록은 아예 만들지 않는다.

금액 단위는 만원이다(format="won"이면 프론트가 억·만 단위로 표시한다)."""

from collections.abc import Iterable

from app.analysis import stats

REPORT_VERSION = 2
MAX_BLOCKS = 10  # notes 블록을 제외한 최대 블록 수. 넘치면 우선순위(order)가 낮은 것부터 뺀다.

# 표시 순서(작을수록 위). 매수 평가 블록 -> 요약 카드 -> 겹쳐 보는 차트 -> 추이 차트 -> 표 -> 한계.
ORDER_PURCHASE = 10
ORDER_STATS = 20
ORDER_OVERLAY = 30
ORDER_CHART = 40
ORDER_TABLE = 60
ORDER_NOTES = 99


# --- 표기 도우미 -----------------------------------------------------------------


def won_short(m: float | None) -> str:
    """프론트 formatWon과 같은 표기('18억 2,500만')."""
    if m is None:
        return "-"
    sign = "-" if m < 0 else ""
    a = int(round(abs(m)))
    eok, man = divmod(a, 10000)
    if eok and man:
        return f"{sign}{eok}억 {man:,}만"
    if eok:
        return f"{sign}{eok}억"
    return f"{sign}{man:,}만"


def pct_text(v: float | None, digits: int = 1) -> str:
    if v is None:
        return "-"
    return f"{'+' if v > 0 else ''}{v:.{digits}f}%"


def tone_of(v: float | None) -> str | None:
    if v is None or v == 0:
        return None
    return "up" if v > 0 else "down"


# --- 블록 생성자 -------------------------------------------------------------------


def _block(kind: str, block_id: str, title: str, *, purpose: str, data_key: str, order: int, width: str, coverage: int = 0, **extra) -> dict:
    return {
        "id": block_id,
        "type": kind,
        "title": title,
        "purpose": purpose,
        "width": width,
        "order": order,
        "data_key": data_key,
        "coverage": coverage,
        **extra,
    }


def stat(label: str, value, fmt: str, *, sub: str | None = None, tone: str | None = None, badge: str | None = None) -> dict:
    """value: 숫자 또는 텍스트(fmt='text'). tone: up/down/None, 숫자 부호에 따른 색."""
    return {"label": label, "value": value, "format": fmt, "sub": sub, "tone": tone, "badge": badge}


def stats_block(block_id, title, items, *, purpose, data_key, order=ORDER_STATS, width="full") -> dict:
    return _block("stats", block_id, title, purpose=purpose, data_key=data_key, order=order, width=width, items=items)


def point(x: str, y: float | None, *, low: bool = False, count: int | None = None) -> dict:
    return {"x": x, "y": y, "low": low, "count": count}


def series(key: str, label: str, points: list[dict], *, kind: str = "line", axis: str = "left", color: str = "blue") -> dict:
    return {"key": key, "label": label, "kind": kind, "axis": axis, "color": color, "points": points}


def chart_block(
    block_id,
    title,
    series_list,
    *,
    purpose,
    data_key,
    y_left,
    y_right=None,
    order=ORDER_CHART,
    width="full",
    subtitle=None,
    footnote=None,
    reference_lines=None,
    badge=None,
) -> dict:
    coverage = max((len(s["points"]) for s in series_list), default=0)
    return _block(
        "chart",
        block_id,
        title,
        purpose=purpose,
        data_key=data_key,
        order=order,
        width=width,
        coverage=coverage,
        subtitle=subtitle,
        footnote=footnote,
        badge=badge,
        y_axes={"left": {"format": y_left}, **({"right": {"format": y_right}} if y_right else {})},
        series=series_list,
        reference_lines=reference_lines or [],
    )


def table_block(block_id, title, columns, rows, *, purpose, data_key, order=ORDER_TABLE, width="full", subtitle=None, footnote=None) -> dict:
    return _block(
        "table", block_id, title, purpose=purpose, data_key=data_key, order=order, width=width, coverage=len(rows),
        subtitle=subtitle, footnote=footnote, columns=columns, rows=rows,
    )


def notes_block(items: list[str]) -> dict:
    return _block("notes", "notes", "계산 전제와 한계", purpose="한계", data_key="notes", order=ORDER_NOTES, width="full", items=items)


# --- 가격(매매) -------------------------------------------------------------------


def _sufficient(monthly: list[dict]) -> list[dict]:
    return [m for m in monthly if not m.get("low_sample")]


def _months_in_period(period: dict) -> int:
    (y1, m1), (y2, m2) = (int(x) for x in period["from"][:7].split("-")), (int(x) for x in period["to"][:7].split("-"))
    return max(1, (y2 - y1) * 12 + (m2 - m1) + 1)


def _first_last_change(monthly: list[dict]) -> tuple[float | None, str | None]:
    ok = _sufficient(monthly)
    if len(ok) < 2:
        return None, None
    return stats.pct_change(ok[0]["median"], ok[-1]["median"]), f"{ok[0]['month']} → {ok[-1]['month']} 월 중위값 기준"


def _by_area_table(block_id: str, by_area: list[dict], *, data_key: str, value_label: str, fmt_note: str) -> dict | None:
    if len(by_area) < 2:
        return None
    rows = [
        {
            "area": a["area"],
            "count": a["count"],
            "median": a["median"],
            "min": a["min"],
            "max": a["max"],
            "change": a.get("half_to_half_change_pct"),
        }
        for a in by_area
    ]
    cols = [
        {"key": "area", "label": "전용면적", "format": "area"},
        {"key": "count", "label": "건수", "format": "count", "align": "right"},
        {"key": "median", "label": f"중위 {value_label}", "format": "won", "align": "right"},
        {"key": "min", "label": "최저", "format": "won", "align": "right"},
        {"key": "max", "label": "최고", "format": "won", "align": "right"},
        {"key": "change", "label": "전반→후반", "format": "pct", "align": "right"},
    ]
    return table_block(
        block_id, "전용면적별 요약", cols, rows, purpose="면적별 비교", data_key=data_key, footnote=f"면적이 다르면 가격 수준이 달라 따로 보여줍니다. {fmt_note}",
        order=ORDER_TABLE,
    )


def sale_blocks(r: dict) -> list[dict]:
    amount, period, area = r["amount"], r["period"], r.get("area_filter")
    s, monthly = amount["summary"], amount["monthly"]
    change, change_sub = _first_last_change(monthly)
    mixed = area is None and len(amount["by_area"]) > 1
    span = f"{period['from'][:7]}~{period['to'][:7]}"
    key = f"{area}:{span}"
    n_months = _months_in_period(period)

    items = [
        stat("기간 중위 거래가", s["median"], "won", sub=f"{s['count']}건 · {won_short(s['min'])}~{won_short(s['max'])}", badge="면적 혼합" if mixed else None),
        stat("기간 내 변화", change, "pct", tone=tone_of(change), sub=change_sub or "표본이 충분한 달이 2개 미만입니다."),
        stat("월평균 거래량", round(s["count"] / n_months, 1), "count", sub=f"{span} · 총 {s['count']}건"),
        stat("최고가 / 최저가", f"{won_short(s['max'])} / {won_short(s['min'])}", "text", sub=f"전용 {area}㎡" if area else "전체 면적"),
    ]
    out = [stats_block("sale-stats", "매매 가격 요약", items, purpose="가격 흐름", data_key=f"stats:sale:{key}")]

    pts = [point(m["month"], m["median"], low=m["low_sample"], count=m["count"]) for m in monthly]
    if pts:
        out.append(
            chart_block(
                "sale-trend", "매매 가격 추이",
                [
                    series("median", "중위 거래가", pts, color="blue"),
                    series("volume", "거래량", [point(m["month"], m["count"]) for m in monthly], kind="bar", axis="right", color="gray"),
                ],
                purpose="가격 흐름", data_key=f"chart:sale:monthly:{area}", y_left="won", y_right="count",
                subtitle="월별 중위 거래가와 거래량" + (" · 전체 면적 혼합" if mixed else f" · 전용 {area}㎡" if area else ""),
                footnote="속이 빈 점은 거래 3건 미만(표본 부족) 달입니다." + (" 면적을 섞은 값이라 면적별 표를 함께 확인하세요." if mixed else ""),
            )
        )
    t = _by_area_table("sale-by-area", amount["by_area"], data_key=f"table:sale:by_area:{key}", value_label="거래가", fmt_note="전반→후반은 기간을 반으로 나눈 중위값 변화입니다.")
    if t:
        out.append(t)
    recent = r.get("recent_transactions") or []
    if recent:
        out.append(
            table_block(
                "sale-recent", "최근 매매 거래",
                [
                    {"key": "date", "label": "계약일", "format": "date"},
                    {"key": "area", "label": "전용면적", "format": "area"},
                    {"key": "floor", "label": "층", "format": "floor"},
                    {"key": "amount", "label": "거래가", "format": "won", "align": "right"},
                ],
                recent, purpose="거래 내역", data_key=f"table:sale:recent:{key}", footnote="해제된 거래는 제외했습니다.",
            )
        )
    return out


# --- 전세·월세 --------------------------------------------------------------------


def rent_blocks(r: dict) -> list[dict]:
    kind, period, area = r["deal_type"], r["period"], r.get("area_filter")
    kid = "jeonse" if kind == "전세" else "wolse"  # 블록 id는 ASCII로
    dep = r["deposit"]
    s, monthly = dep["summary"], dep["monthly"]
    change, change_sub = _first_last_change(monthly)
    span = f"{period['from'][:7]}~{period['to'][:7]}"
    key = f"{kind}:{area}:{span}"
    n_months = _months_in_period(period)
    mixed = area is None and len(dep["by_area"]) > 1
    rent_summary = (r.get("monthly_rent") or {}).get("summary")

    items = [
        stat(f"기간 중위 보증금", s["median"], "won", sub=f"{s['count']}건 · {won_short(s['min'])}~{won_short(s['max'])}", badge="면적 혼합" if mixed else None),
        stat("기간 내 변화", change, "pct", tone=tone_of(change), sub=change_sub or "표본이 충분한 달이 2개 미만입니다."),
        stat("월평균 거래량", round(s["count"] / n_months, 1), "count", sub=f"{span} · 총 {s['count']}건"),
    ]
    if kind == "월세" and rent_summary:
        items.append(stat("중위 월세", rent_summary["median"], "won", sub=f"{won_short(rent_summary['min'])}~{won_short(rent_summary['max'])}"))
    else:
        items.append(stat("최고 / 최저 보증금", f"{won_short(s['max'])} / {won_short(s['min'])}", "text", sub=f"전용 {area}㎡" if area else "전체 면적"))
    out = [stats_block(f"{kid}-stats", f"{kind} 시세 요약", items, purpose=f"{kind} 흐름", data_key=f"stats:rent:{key}")]

    pts = [point(m["month"], m["median"], low=m["low_sample"], count=m["count"]) for m in monthly]
    if pts:
        ser = [series("deposit", "중위 보증금", pts, color="teal")]
        y_right = "count"
        if kind == "월세" and r.get("monthly_rent"):
            ser.append(series("rent", "중위 월세", [point(m["month"], m["median"], low=m["low_sample"], count=m["count"]) for m in r["monthly_rent"]["monthly"]], axis="right", color="amber"))
            y_right = "won"
        else:
            ser.append(series("volume", "거래량", [point(m["month"], m["count"]) for m in monthly], kind="bar", axis="right", color="gray"))
        out.append(
            chart_block(
                f"{kid}-trend", f"{kind} 가격 추이", ser, purpose=f"{kind} 흐름", data_key=f"chart:rent:{kind}:{area}", y_left="won", y_right=y_right,
                subtitle=f"월별 중위 보증금{'·월세' if kind == '월세' else '과 거래량'}" + (" · 전체 면적 혼합" if mixed else f" · 전용 {area}㎡" if area else ""),
                footnote="속이 빈 점은 거래 3건 미만(표본 부족) 달입니다."
                + (" 월세는 보증금 규모에 따라 월세금이 크게 달라 해석에 주의하세요." if kind == "월세" else ""),
            )
        )
    t = _by_area_table(f"{kid}-by-area", dep["by_area"], data_key=f"table:rent:by_area:{key}", value_label="보증금", fmt_note="")
    if t:
        out.append(t)
    recent = r.get("recent_transactions") or []
    if recent:
        cols = [
            {"key": "date", "label": "계약일", "format": "date"},
            {"key": "area", "label": "전용면적", "format": "area"},
            {"key": "floor", "label": "층", "format": "floor"},
            {"key": "deposit", "label": "보증금", "format": "won", "align": "right"},
        ]
        if kind == "월세":
            cols.append({"key": "rent", "label": "월세", "format": "won", "align": "right"})
        out.append(table_block(f"{kid}-recent", f"최근 {kind} 거래", cols, recent, purpose="거래 내역", data_key=f"table:rent:recent:{key}"))
    return out


# --- 기간 비교 통계 -----------------------------------------------------------------


def price_stats_blocks(r: dict) -> list[dict]:
    cur, prev, ch = r["current"], r["previous"], r.get("change")
    kind, area = r["deal_type"], r.get("area_filter")
    metric = "거래가" if kind == "매매" else "보증금"
    items = [
        stat(f"중위 {metric}", cur["median"], "won", sub=f"직전 기간 {won_short(prev['median'])}" if prev["median"] is not None else "직전 기간 거래 없음"),
        stat(f"중위 {metric} 변화", ch["median_change_pct"] if ch else None, "pct", tone=tone_of(ch["median_change_pct"]) if ch else None,
             sub=f"{prev['from']}~{prev['to']} 대비" if ch else "표본 부족으로 비교하지 않았습니다."),
        stat("거래량 변화", ch["volume_change_pct"] if ch else None, "pct", tone=tone_of(ch["volume_change_pct"]) if ch else None, sub=f"{prev['count']}건 → {cur['count']}건"),
    ]
    ratios = r.get("jeonse_ratio_pct")
    if ratios and ratios.get("current") is not None:
        items.append(stat("전세가율", ratios["current"], "pct_plain", sub=f"직전 기간 {ratios['previous']}%" if ratios.get("previous") is not None else None))
    else:
        items.append(stat("평균 변화", ch["avg_change_pct"] if ch else None, "pct", tone=tone_of(ch["avg_change_pct"]) if ch else None, sub="평균은 이상치 영향이 커 참고용입니다."))
    span = f"{cur['from']}~{cur['to']}"
    kid = {"매매": "sale", "전세": "jeonse"}.get(kind, "wolse")
    return [
        stats_block(f"compare-{kid}", f"{kind} 기간 비교", items, purpose="기간 비교", data_key=f"stats:compare:{kind}:{area}:{span}")
    ]


# --- 금리 -------------------------------------------------------------------------


def econ_blocks(r: dict) -> list[dict]:
    s, name, ind = r["summary"], r["name"], r["indicator"]
    prev = r.get("previous_period")
    items = [
        stat("기간 말 수준", s["end_value"], "rate", sub=f"기간 시작 {s['start_value']:.2f}%"),
        stat("기간 내 변화", s["change_pt"], "pp", tone=tone_of(s["change_pt"]), sub=f"{r['period']['from']} → {r['period']['to']}"),
        stat("기간 평균", s["avg"], "rate", sub=(f"직전 같은 기간 평균 대비 {prev['avg_diff_pt']:+.2f}%p" if prev else "직전 기간 비교 데이터 없음")),
        stat("최고 / 최저", f"{s['max']:.2f}% / {s['min']:.2f}%", "text"),
    ]
    out = [stats_block(f"econ-{ind}-stats", name, items, purpose="금리 수준", data_key=f"stats:econ:{ind}:{r['period']['from']}:{r['period']['to']}")]
    pts = [point(p["month"], p["value"]) for p in r["series"]]
    changes = r.get("changes") or []
    foot = "변동 시점: " + ", ".join(f"{c['month']} {c['diff_pt']:+.2f}%p" for c in changes[:8]) + (" 등" if len(changes) > 8 else "") if changes else "기간 중 변동이 없었습니다."
    out.append(
        chart_block(f"econ-{ind}-chart", f"{name} 추이", [series("value", name, pts, color="amber")], purpose="금리 수준",
                    data_key=f"chart:econ:{ind}", y_left="rate", subtitle="월별", footnote=foot)
    )
    return out


# --- 겹쳐 보는 블록(분석 목적이 다른 별도 블록) ----------------------------------------


def _pick(results: Iterable[tuple[str, dict, dict]], name: str) -> list[tuple[dict, dict]]:
    return [(a, r) for n, a, r in results if n == name]


def overlay_blocks(results: list[tuple[str, dict, dict]]) -> list[dict]:
    out: list[dict] = []
    sales = _pick(results, "get_sale_data")
    econs = _pick(results, "get_economic_data")
    rents = [(a, r) for a, r in _pick(results, "get_rent_data") if r.get("deal_type") == "전세"]

    if sales and econs:
        _, sale = max(sales, key=lambda t: len(t[1]["amount"]["monthly"]))
        price_pts = [point(m["month"], m["median"], low=m["low_sample"], count=m["count"]) for m in sale["amount"]["monthly"]]
        price_months = {p["x"] for p in price_pts}
        ser = [series("price", "중위 매매가", price_pts, color="blue")]
        colors = {"base_rate": "amber", "mortgage_rate": "purple"}
        overlap = 0
        best = {}
        for _, e in econs:  # 같은 지표를 여러 번 불렀으면 더 긴 것을 쓴다
            if e["indicator"] not in best or len(e["series"]) > len(best[e["indicator"]]["series"]):
                best[e["indicator"]] = e
        for ind, e in best.items():
            ser.append(series(ind, e["name"], [point(p["month"], p["value"]) for p in e["series"]], axis="right", color=colors.get(ind, "teal")))
            overlap = max(overlap, len(price_months & {p["month"] for p in e["series"]}))
        if overlap >= 3:
            out.append(
                chart_block(
                    "overlay-rate-price", "금리와 매매가 추이", ser, purpose="금리 영향", data_key="overlay:rate_price", y_left="won", y_right="rate",
                    order=ORDER_OVERLAY, subtitle="같은 기간의 금리(오른쪽)와 월별 중위 매매가(왼쪽)",
                    footnote="같은 시기에 움직였다는 사실만으로 금리가 가격 변동의 원인이라고 단정할 수 없습니다.",
                )
            )
    if sales and rents:
        _, sale = max(sales, key=lambda t: len(t[1]["amount"]["monthly"]))
        _, rent = max(rents, key=lambda t: len(t[1]["deposit"]["monthly"]))
        if sale.get("area_filter") == rent.get("area_filter"):
            sm = {m["month"]: m for m in sale["amount"]["monthly"]}
            pts = []
            for m in rent["deposit"]["monthly"]:
                s = sm.get(m["month"])
                if s and s["median"]:
                    pts.append(point(m["month"], round(m["median"] / s["median"] * 100, 1), low=m["low_sample"] or s["low_sample"], count=min(m["count"], s["count"])))
            if len(pts) >= 3:
                out.append(
                    chart_block(
                        "overlay-jeonse-ratio", "전세가율 추이", [series("ratio", "전세가율", pts, color="teal")], purpose="전세가율",
                        data_key="overlay:jeonse_ratio", y_left="pct_plain", order=ORDER_OVERLAY, subtitle="월별 전세 중위 보증금 ÷ 매매 중위가",
                        footnote="매매·전세가 모두 거래가 있는 달만 계산했고, 속이 빈 점은 어느 한쪽이 3건 미만인 달입니다.",
                    )
                )
    return out


# --- 매수 평가(analyze_purchase) -------------------------------------------------------


def purchase_blocks(r: dict) -> tuple[list[dict], str]:
    inp, perf, aft, ctx, rent, risk, dist = (
        r["inputs"], r["performance"], r["after_purchase"], r["purchase_context"], r["rent"], r["risk"], r["district"],
    )
    ref, j = aft["reference"], rent["jeonse"]
    dep = inp["jeonse_deposit"]

    header = f"{inp['purchase_date']} 매수 → {inp['as_of']} 기준 · 전용 {inp['area']}㎡"
    if not r["purchase_trade_in_db"]["found"]:
        header += " · 입력한 거래를 DB에서 찾지 못함"

    row1 = [
        stat("매수가", inp["price"], "won", sub=(f"전세 승계 {won_short(dep)} · 전세가율 {perf['jeonse_ratio_at_purchase_pct'] if perf['jeonse_ratio_at_purchase_pct'] is not None else '-'}%" if dep is not None else "전세 승계 정보 없음")),
        stat("현재 추정가", ref["price"] if ref else None, "won", tone=tone_of(aft["price_change_pct"]), badge="신뢰도 낮음" if ref and ref["low_confidence"] else None,
             sub=(f"매수가 대비 {pct_text(aft['price_change_pct'])} · {ref['basis']}" if ref else "최근 거래 표본이 부족해 계산하지 못했습니다.")),
        stat("투자금 대비 수익률", perf["roi_pct"], "pct", tone=tone_of(perf["roi_pct"]),
             sub=(f"실투자금 {won_short(perf['invested'])} · 평가 차익 {won_short(perf['profit'])}" + (f" · 연환산 {pct_text(perf['annualized_roi_pct'])}" if perf["annualized_roi_pct"] is not None else "")
                  if perf["invested"] is not None else "전세보증금을 알려주면 계산합니다.")),
        stat("가격 적정성", f"하위 {ctx['price_rank_pct']}%" if ctx["price_rank_pct"] is not None else None, "text",
             sub=(f"전후 ±{ctx['window_days']}일 거래 중위값 {won_short(ctx['median'])} 대비 {pct_text(ctx['price_vs_median_pct'])}"
                  + (f" · 같은 층 구간({ctx['floor']['band']}) {pct_text(ctx['floor']['price_vs_same_band_median_pct'])}" if ctx["floor"]["price_vs_same_band_median_pct"] is not None else "")
                  if ctx["median"] is not None else "비교할 거래 표본이 부족합니다.")),
    ]
    gap = j["recent_market_minus_deposit"]
    row2 = [
        stat("전세 시세", j["recent"]["median"], "won",
             sub=(f"매수 시점 {won_short(j['near_purchase']['median'])} → {pct_text(j['change_pct'])}" + (f" · 보증금보다 {won_short(abs(gap))} {'높음' if gap >= 0 else '낮음'}" if gap is not None else "")
                  if j["near_purchase"]["median"] is not None else "전세 거래 표본이 부족합니다.")),
        stat("최대 낙폭", risk["max_drawdown_pct"], "pct", tone="down" if risk["max_drawdown_pct"] else None,
             sub=("표본이 충분한 구간이 없습니다." if risk["max_drawdown_pct"] is None else f"{risk['granularity']} 중위값 기준 고점 대비" + (f" ({risk['max_drawdown_period']})" if risk["max_drawdown_period"] else ""))),
        stat("지역 대비", dist["relative_pp"] if dist else None, "pp", tone=tone_of(dist["relative_pp"]) if dist else None,
             sub=(f"지역 {pct_text(dist['district_change_pct'])} · 이 단지 {pct_text(dist['complex_change_pct'])}" if dist else "지역 비교 불가")),
    ]
    out = [
        stats_block("purchase-core", "매수 평가 핵심 지표", row1, purpose="매수 평가", data_key="purchase:core", order=ORDER_PURCHASE),
        stats_block("purchase-sub", "전세·위험·지역 지표", row2, purpose="매수 평가", data_key="purchase:sub", order=ORDER_PURCHASE + 1),
    ]

    periodic = aft["periodic"]
    pts = [point(p["period"], p["median"], low=p["low_sample"], count=p["count"]) for p in periodic["series"] if p["median"] is not None]
    if pts:
        out.append(
            chart_block(
                "purchase-trend", "매수 이후 가격 추이", [series("median", "중위값", pts, color="blue")], purpose="매수 평가", data_key="purchase:trend",
                y_left="won", order=ORDER_PURCHASE + 2, subtitle=f"{periodic['granularity']}별 같은 면적 중위값",
                footnote="속이 빈 점은 거래 3건 미만(표본 부족) 구간입니다.",
                reference_lines=[{"y": inp["price"], "label": f"매수가 {won_short(inp['price'])}", "axis": "left"}],
            )
        )
    near = ctx["nearby_transactions"]
    if near:
        band = ctx["floor"]["band"]
        rows = [{**{k: n[k] for k in ("date", "floor", "amount")}, "diff": n["diff_vs_purchase_pct"], "_hl": ["floor"] if band and n["floor_band"] == band else []} for n in near]
        out.append(
            table_block(
                "purchase-nearby", "매수 시점 전후 같은 면적 거래",
                [
                    {"key": "date", "label": "계약일", "format": "date"},
                    {"key": "floor", "label": "층", "format": "floor"},
                    {"key": "amount", "label": "거래가", "format": "won", "align": "right"},
                    {"key": "diff", "label": "매수가 대비", "format": "pct", "align": "right"},
                ],
                rows, purpose="매수 평가", data_key="purchase:nearby", order=ORDER_PURCHASE + 3, width="half",
                subtitle=f"±{ctx['window_days']}일 · {ctx['count']}건",
                footnote=(f"파란색은 매수한 층과 같은 층 구간({band})입니다. " if band else "매수한 층을 알 수 없어 층 구간 비교는 하지 않았습니다. ") + "해제된 거래와 매수 거래 본인은 제외했습니다.",
            )
        )
    if dist:
        q = [x for x in dist["quarterly"] if x["district_median"] is not None or x["complex_median"] is not None]
        if len(q) >= 2:
            out.append(
                chart_block(
                    "purchase-district", "지역 대비 비교",
                    [
                        series("district", "지역(같은 면적대)", [point(x["quarter"], x["district_median"], count=x["district_count"]) for x in q], color="gray"),
                        series("complex", "이 단지", [point(x["quarter"], x["complex_median"], count=x["complex_count"]) for x in q], color="blue"),
                    ],
                    purpose="매수 평가", data_key="purchase:district", y_left="won", order=ORDER_PURCHASE + 4, width="half",
                    subtitle=(f"지역 대비 {dist['relative_pp']:+g}%p" if dist["relative_pp"] is not None else None),
                    footnote=f"{dist['scope']} 중위값 변화: 지역 {pct_text(dist['district_change_pct'])} · 이 단지 {pct_text(dist['complex_change_pct'])}",
                )
            )
    return out, header


# --- 조립 -------------------------------------------------------------------------


_BUILDERS = {
    "get_sale_data": sale_blocks,
    "get_rent_data": rent_blocks,
    "get_price_statistics": price_stats_blocks,
    "get_economic_data": econ_blocks,
}


def dedupe(blocks: list[dict]) -> list[dict]:
    """같은 데이터(data_key)는 하나만 남긴다. 범위가 더 넓은(coverage 큰) 블록을 우선하고, 같으면 먼저 만든 것을 쓴다."""
    best: dict[str, dict] = {}
    for b in blocks:
        cur = best.get(b["data_key"])
        if cur is None or b["coverage"] > cur["coverage"]:
            best[b["data_key"]] = b
    kept = {id(b) for b in best.values()}
    return [b for b in blocks if id(b) in kept]


def build_report(results: list[tuple[str, dict, dict]]) -> dict | None:
    """results: [(tool_name, args, result)] - status가 ok인 Tool 결과만. 화면에 보여줄 블록이 없으면 None."""
    blocks: list[dict] = []
    header = None
    notes: list[str] = []
    for name, _args, res in results:
        for n in res.get("notes") or []:
            if n not in notes:
                notes.append(n)
        if name == "analyze_purchase":
            b, header = purchase_blocks(res)
            blocks += b
        elif name in _BUILDERS:
            blocks += _BUILDERS[name](res)
    blocks += overlay_blocks(results)
    if not blocks:
        return None

    blocks = dedupe(blocks)
    blocks.sort(key=lambda b: b["order"])  # 안정 정렬: 같은 order는 Tool 실행 순서 유지
    if len(blocks) > MAX_BLOCKS:
        blocks = blocks[:MAX_BLOCKS]
    if notes:
        blocks.append(notes_block(notes))
    for b in blocks:
        b.pop("data_key", None)
        b.pop("coverage", None)
        b.pop("order", None)
    return {"version": REPORT_VERSION, "header": header, "blocks": blocks}
