"""내부 DB(매매/전월세 실거래, 공시가격) 조회 Tool의 실제 구현.
LLM은 이 함수들의 '인자'만 정할 수 있고, SQL을 쓰거나 통계를 계산하지 못한다 - 모든 값은 여기서 DB로 읽어 Python으로 계산한다.
조회 결과는 모두 JSON 직렬화 가능한 dict이며, status/notes로 '데이터 없음/표본 부족'을 명시한다."""

import calendar
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import Integer, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis import purchase as pc
from app.analysis import stats
from app.analysis.money import format_manwon
from app.collection.parsing import normalize_official_price_item
from app.db.models import Complex, RentTransaction, SaleTransaction, UserFavoriteComplex
from app.db.queries import of_complex
from app.services import official_price_service

MAX_ROWS = 20000  # 한 번의 Tool 호출이 읽는 최대 거래 건수(안전장치)
MAX_RANGE_YEARS = 30
RECENT_TRANSACTIONS = 10
SAMPLE_UNITS = 15


class ToolArgumentError(ValueError):
    """LLM이 넘긴 Tool 인자가 잘못됨. 메시지는 LLM에게 그대로 돌려줘 스스로 고치게 한다."""


@dataclass
class AnalysisContext:
    db: AsyncSession
    complex: Complex
    user_id: int | None  # 게스트(비로그인) 호출이면 None - 즐겨찾기/선호 동호수를 쓸 수 없다.


_DATE_RE = re.compile(r"^(\d{4})(?:-(\d{1,2}))?(?:-(\d{1,2}))?$")


def parse_date(value: str, *, end: bool) -> date:
    """'2025' / '2025-03' / '2025-03-15' 형식을 받는다. 시작일이면 기간의 첫날, 종료일이면 마지막 날로 해석한다."""
    match = _DATE_RE.match((value or "").strip())
    if not match:
        raise ToolArgumentError(f"날짜 형식이 잘못되었습니다: '{value}'. YYYY, YYYY-MM, YYYY-MM-DD 중 하나로 입력하세요.")
    year, month, day = (int(g) if g else None for g in match.groups())
    try:
        if month is None:
            return date(year, 12, 31) if end else date(year, 1, 1)
        if day is None:
            return date(year, month, calendar.monthrange(year, month)[1]) if end else date(year, month, 1)
        return date(year, month, day)
    except ValueError:
        raise ToolArgumentError(f"존재하지 않는 날짜입니다: '{value}'.")


def parse_range(date_from: str, date_to: str) -> tuple[date, date]:
    start, end = parse_date(date_from, end=False), parse_date(date_to, end=True)
    if start > end:
        raise ToolArgumentError(f"date_from({start})이 date_to({end})보다 늦습니다.")
    if (end.year - start.year) > MAX_RANGE_YEARS:
        raise ToolArgumentError(f"조회 기간은 최대 {MAX_RANGE_YEARS}년까지입니다.")
    return start, end


def _month_key(d: date) -> int:
    return d.year * 100 + d.month


async def _load_sales(ctx: AnalysisContext, start: date, end: date, area: float | None) -> list[dict]:
    col_key = cast(SaleTransaction.deal_year, Integer) * 100 + cast(SaleTransaction.deal_month, Integer)
    stmt = (
        select(
            SaleTransaction.deal_year,
            SaleTransaction.deal_month,
            SaleTransaction.deal_day,
            SaleTransaction.deal_amount,
            SaleTransaction.exclu_use_ar,
            SaleTransaction.floor,
        )
        .where(of_complex(SaleTransaction, ctx.complex.kapt_code))
        .where(col_key >= _month_key(start), col_key <= _month_key(end))
        # 해제된 거래(cdeal_type='O')는 실제 거래가 성립하지 않았으므로 통계에서 뺀다.
        .where(or_(SaleTransaction.cdeal_type.is_(None), SaleTransaction.cdeal_type != "O"))
        .limit(MAX_ROWS)
    )
    if area is not None:
        stmt = stmt.where(SaleTransaction.exclu_use_ar == Decimal(str(round(area, 2))))
    rows = (await ctx.db.execute(stmt)).all()
    records = []
    for y, m, d, amount, ar, floor in rows:
        try:
            deal_date = date(y, m, d)
        except ValueError:
            continue
        if start <= deal_date <= end:
            records.append(
                {"date": deal_date, "amount": amount, "area": float(ar) if ar is not None else None, "floor": floor}
            )
    return records


async def _load_rents(
    ctx: AnalysisContext, rent_type: str, start: date, end: date, area: float | None
) -> list[dict]:
    col_key = cast(RentTransaction.deal_year, Integer) * 100 + cast(RentTransaction.deal_month, Integer)
    stmt = (
        select(
            RentTransaction.deal_year,
            RentTransaction.deal_month,
            RentTransaction.deal_day,
            RentTransaction.deposit,
            RentTransaction.monthly_rent,
            RentTransaction.exclu_use_ar,
            RentTransaction.floor,
        )
        .where(of_complex(RentTransaction, ctx.complex.kapt_code))
        .where(col_key >= _month_key(start), col_key <= _month_key(end))
        .limit(MAX_ROWS)
    )
    # monthly_rent == 0 이면 전세, 아니면 월세 (기존 API와 같은 구분 규칙)
    stmt = stmt.where(RentTransaction.monthly_rent == 0) if rent_type == "전세" else stmt.where(
        RentTransaction.monthly_rent > 0
    )
    if area is not None:
        stmt = stmt.where(RentTransaction.exclu_use_ar == Decimal(str(round(area, 2))))
    rows = (await ctx.db.execute(stmt)).all()
    records = []
    for y, m, d, deposit, rent, ar, floor in rows:
        try:
            deal_date = date(y, m, d)
        except ValueError:
            continue
        if start <= deal_date <= end:
            records.append(
                {
                    "date": deal_date,
                    "deposit": deposit,
                    "rent": rent,
                    "area": float(ar) if ar is not None else None,
                    "floor": floor,
                }
            )
    return records


def _recent(records: list[dict], fields: list[str]) -> list[dict]:
    rows = sorted(records, key=lambda r: r["date"], reverse=True)[:RECENT_TRANSACTIONS]
    return [{"date": r["date"].isoformat(), "area": r["area"], "floor": r["floor"], **{f: r[f] for f in fields}} for r in rows]


def _metric_block(records: list[dict], key: str) -> dict:
    series = stats.monthly_series(records, key)
    return {
        "summary": stats.summarize([r[key] for r in records]),
        "monthly": series,
        "by_area": stats.area_breakdown(records, key),
    }


async def get_sale_data(ctx: AnalysisContext, date_from: str, date_to: str, area: float | None = None) -> dict:
    start, end = parse_range(date_from, date_to)
    records = await _load_sales(ctx, start, end, area)
    base = {
        "deal_type": "매매",
        "unit": "만원",
        "period": {"from": start.isoformat(), "to": end.isoformat()},
        "area_filter": area,
        "note_cancelled": "해제된 거래는 제외했습니다.",
    }
    if not records:
        return {**base, "status": "no_data", "notes": stats.sample_notes(0, [])}
    block = _metric_block(records, "amount")
    return {
        **base,
        "status": "ok",
        "amount": block,
        "recent_transactions": _recent(records, ["amount"]),
        "notes": stats.sample_notes(len(records), block["monthly"]),
    }


async def get_rent_data(
    ctx: AnalysisContext, rent_type: str, date_from: str, date_to: str, area: float | None = None
) -> dict:
    if rent_type not in ("전세", "월세"):
        raise ToolArgumentError("rent_type은 '전세' 또는 '월세'여야 합니다.")
    start, end = parse_range(date_from, date_to)
    records = await _load_rents(ctx, rent_type, start, end, area)
    base = {
        "deal_type": rent_type,
        "unit": "만원",
        "period": {"from": start.isoformat(), "to": end.isoformat()},
        "area_filter": area,
    }
    if not records:
        return {**base, "status": "no_data", "notes": stats.sample_notes(0, [])}
    deposit_block = _metric_block(records, "deposit")
    result = {
        **base,
        "status": "ok",
        "deposit": deposit_block,
        "recent_transactions": _recent(records, ["deposit", "rent"]),
        "notes": stats.sample_notes(len(records), deposit_block["monthly"]),
    }
    if rent_type == "월세":
        result["monthly_rent"] = _metric_block(records, "rent")
    return result


async def _period_summary(ctx: AnalysisContext, deal_type: str, start: date, end: date, area: float | None) -> dict:
    if deal_type == "매매":
        records = await _load_sales(ctx, start, end, area)
        values = [r["amount"] for r in records]
    else:
        records = await _load_rents(ctx, deal_type, start, end, area)
        values = [r["deposit"] for r in records]
    return {"from": start.isoformat(), "to": end.isoformat(), **stats.summarize(values)}


def _compare(current: dict, previous: dict) -> dict:
    return {
        "volume_change_pct": stats.pct_change(previous["count"], current["count"]),
        "avg_change_pct": stats.pct_change(previous["avg"], current["avg"]),
        "median_change_pct": stats.pct_change(previous["median"], current["median"]),
    }


async def get_price_statistics(
    ctx: AnalysisContext, deal_type: str, date_from: str, date_to: str, area: float | None = None
) -> dict:
    """지정 기간과 '같은 길이의 직전 기간'을 비교한 통계 + 전세가율(전세 보증금 중위 / 매매가 중위)."""
    if deal_type not in ("매매", "전세", "월세"):
        raise ToolArgumentError("deal_type은 '매매', '전세', '월세' 중 하나여야 합니다.")
    start, end = parse_range(date_from, date_to)
    prev_start, prev_end = stats.previous_period(start, end)

    current = await _period_summary(ctx, deal_type, start, end, area)
    previous = await _period_summary(ctx, deal_type, prev_start, prev_end, area)

    notes = stats.sample_notes(current["count"], [])
    if previous["count"] < stats.MIN_SAMPLE:
        notes.append(f"직전 기간({prev_start}~{prev_end}) 거래가 {previous['count']}건이라 변동률 비교의 신뢰도가 낮습니다.")
    if current["count"] < stats.MIN_SAMPLE:
        change = None
    else:
        change = _compare(current, previous) if previous["count"] >= stats.MIN_SAMPLE else None
    result = {
        "status": "ok" if current["count"] else "no_data",
        "deal_type": deal_type,
        "metric": "거래금액" if deal_type == "매매" else "보증금",
        "unit": "만원",
        "area_filter": area,
        "current": current,
        "previous": previous,
        "change": change,
        "notes": notes,
    }

    if deal_type in ("매매", "전세"):
        ratios = {}
        for label, (s, e) in {"current": (start, end), "previous": (prev_start, prev_end)}.items():
            sale = await _period_summary(ctx, "매매", s, e, area)
            jeonse = await _period_summary(ctx, "전세", s, e, area)
            enough = sale["count"] >= stats.MIN_SAMPLE and jeonse["count"] >= stats.MIN_SAMPLE
            ratios[label] = (
                round(jeonse["median"] / sale["median"] * 100, 1) if enough and sale["median"] else None
            )
            ratios[f"{label}_samples"] = {"sale": sale["count"], "jeonse": jeonse["count"]}
        result["jeonse_ratio_pct"] = ratios
        if ratios["current"] is None:
            notes.append("전세가율은 매매·전세 거래가 각각 충분하지 않아 계산하지 못했습니다.")
    return result


DISTRICT_AREA_TOLERANCE = 3.0  # 지역 비교 시 전용면적 허용 오차(㎡)


async def _load_district_sales(ctx: AnalysisContext, start: date, end: date, area: float) -> list[dict]:
    """같은 시군구(sgg_cd)의 비슷한 면적 매매. 단지에 매칭되지 않은 거래도 지역 집계에는 포함한다."""
    col_key = cast(SaleTransaction.deal_year, Integer) * 100 + cast(SaleTransaction.deal_month, Integer)
    stmt = (
        select(SaleTransaction.deal_year, SaleTransaction.deal_month, SaleTransaction.deal_day, SaleTransaction.deal_amount)
        .where(SaleTransaction.sgg_cd == ctx.complex.sigungu_code)
        .where(SaleTransaction.exclu_use_ar >= Decimal(str(round(area - DISTRICT_AREA_TOLERANCE, 2))))
        .where(SaleTransaction.exclu_use_ar <= Decimal(str(round(area + DISTRICT_AREA_TOLERANCE, 2))))
        .where(col_key >= _month_key(start), col_key <= _month_key(end))
        .where(or_(SaleTransaction.cdeal_type.is_(None), SaleTransaction.cdeal_type != "O"))
        .limit(MAX_ROWS)
    )
    records = []
    for y, m, d, amount in (await ctx.db.execute(stmt)).all():
        try:
            deal_date = date(y, m, d)
        except ValueError:
            continue
        if start <= deal_date <= end:
            records.append({"date": deal_date, "amount": amount})
    return records


def _district_label(ctx: AnalysisContext) -> str:
    for token in (ctx.complex.address or "").split():
        if token.endswith(("구", "군")) and len(token) >= 2:
            return token
    return f"시군구 {ctx.complex.sigungu_code}"


async def analyze_purchase(
    ctx: AnalysisContext,
    purchase_date: str,
    price: int,
    area: float,
    floor: int | None = None,
    jeonse_deposit: int | None = None,
    extra_costs: int | None = None,
    as_of: str | None = None,
) -> dict:
    """과거 매수 한 건을 평가하는 계산 묶음(매수 시점·가격 적정성, 이후 추세, 전월세, 성과, 위험, 지역 비교).
    모든 값은 내부 DB 실거래로 Python에서 계산한다. 금액 단위는 만원."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", purchase_date.strip()):
        raise ToolArgumentError("purchase_date는 YYYY-MM-DD 형식이어야 합니다.")
    bought = parse_date(purchase_date.strip(), end=False)
    today = date.today()
    asof = min(parse_date(as_of.strip(), end=True), today) if as_of else today
    if bought > today:
        raise ToolArgumentError("매수일이 오늘보다 미래입니다.")
    if asof <= bought:
        raise ToolArgumentError("as_of(기준일)는 매수일보다 늦어야 합니다.")
    if price <= 0:
        raise ToolArgumentError("price는 0보다 커야 합니다.")
    if jeonse_deposit is not None and jeonse_deposit >= price:
        raise ToolArgumentError("jeonse_deposit(전세보증금)이 매수가 이상입니다. 단위(만원)를 확인하세요.")

    start = pc.shift_months(bought, -15)
    base = {
        "unit": "만원",
        "period": {"from": bought.isoformat(), "to": asof.isoformat()},
        "area": area,
    }
    sales = await _load_sales(ctx, start, asof, area)
    if not sales:
        cov = await describe_coverage(ctx)
        areas = ", ".join(str(a) for a in cov["areas"]) or "없음"
        return {**base, "status": "no_data", "notes": [f"전용면적 {area}㎡의 매매 거래가 {start}~{asof}에 없습니다. 보유 면적: {areas}"]}

    years = (asof - bought).days / 365.25
    notes: list[str] = []
    own = pc.find_purchase_trade(sales, bought, price, floor)
    if own is None:
        notes.append("입력하신 매수일·금액과 일치하는 거래를 실거래 DB에서 찾지 못했습니다(신고 지연, 면적 불일치 또는 입력 차이 가능). 입력값을 기준으로 계산했습니다.")

    context, n = pc.purchase_context(sales, bought, price, floor, own)
    notes += n
    band = context["floor"]["band"]
    after, n = pc.after_purchase(sales, bought, asof, price, band)
    notes += n
    ref_price = after["reference"]["price"] if after["reference"] else None

    jeonse = await _load_rents(ctx, "전세", start, asof, area)
    wolse = await _load_rents(ctx, "월세", start, asof, area)
    rent, n = pc.rent_context(jeonse, wolse, bought, asof, jeonse_deposit, context["median"], ref_price)
    notes += n
    perf, n = pc.performance(price, jeonse_deposit, extra_costs, ref_price, years)
    notes += n
    risk, n = pc.risk(after["periodic"]["series"], after["periodic"]["granularity"], price, jeonse_deposit, rent["jeonse"]["recent"]["median"])
    notes += n

    district = None
    if ctx.complex.sigungu_code:
        district_records = await _load_district_sales(ctx, start, asof, area)
        district, n = pc.district_compare(district_records, sales, bought, asof, _district_label(ctx))
        notes += n
    else:
        notes.append("단지의 시군구 코드를 몰라 지역 비교를 하지 못했습니다.")

    result = {
        **base,
        "status": "ok",
        "inputs": {
            "purchase_date": bought.isoformat(),
            "price": price,
            "price_text": format_manwon(price),
            "area": area,
            "floor": floor,
            "jeonse_deposit": jeonse_deposit,
            "jeonse_deposit_text": format_manwon(jeonse_deposit),
            "extra_costs": extra_costs,
            "as_of": asof.isoformat(),
            "years_held": round(years, 2),
        },
        "purchase_trade_in_db": {"found": own is not None, "floor": own["floor"] if own else None},
        "purchase_context": context,
        "after_purchase": after,
        "rent": rent,
        "performance": {**perf, "reference_price_text": format_manwon(perf["reference_price"]), "profit_text": format_manwon(perf["profit"]), "invested_text": format_manwon(perf["invested"])},
        "risk": risk,
        "price_moves": pc.price_moves(sales),
        "district": district,
        "notes": notes,
    }
    # 코드가 만든 근거 문장을 앞쪽에 둔다(길이 제한으로 뒤가 잘려도 핵심이 남도록).
    highlights = pc.build_highlights(result)
    return {k: v for k, v in [*list(result.items())[:5], ("highlights", highlights), ("answer_guide", pc.ANSWER_GUIDE), *list(result.items())[5:]]}


async def get_official_price(ctx: AnalysisContext, dong: str | None = None, ho: str | None = None) -> dict:
    """브이월드 공동주택 공시가격(연도별). 공시가격은 동/호 단위 값이라 하나의 동/호를 정해야 연도별 비교가 가능하다.
    동/호를 안 주면 사용자가 즐겨찾기에 저장한 선호 동/호를 쓰고, 그것도 없으면 선택 가능한 동/호 예시만 돌려준다."""
    c = ctx.complex
    pnu = official_price_service.derive_pnu(c.bjd_code, c.address)
    if pnu is None:
        return {"status": "unavailable", "notes": ["이 단지는 주소 정보가 없어 공시가격을 조회할 수 없습니다."]}

    used_preferred = False
    if not (dong and ho) and ctx.user_id is not None:
        fav = await ctx.db.get(UserFavoriteComplex, {"user_id": ctx.user_id, "complex_id": c.kapt_code})
        if fav and fav.preferred_dong and fav.preferred_ho:
            dong, ho, used_preferred = fav.preferred_dong, fav.preferred_ho, True

    if not (dong and ho):
        for year in range(date.today().year, date.today().year - 6, -1):
            items = await official_price_service.fetch_price_items(pnu, std_year=str(year))
            if items is None:
                return {"status": "error", "notes": ["공시가격 API 호출에 실패했습니다."]}
            if items:
                units = {}
                for raw in items:
                    normalized, _ = normalize_official_price_item(raw)
                    if normalized:
                        units[(normalized["dong_nm"], normalized["ho_nm"])] = normalized["exclu_use_ar"]
                sample = [{"dong": d, "ho": h, "area": a} for (d, h), a in sorted(units.items())[:SAMPLE_UNITS]]
                return {
                    "status": "need_unit",
                    "notes": [
                        "공시가격은 동/호별 값이라 하나를 지정해야 연도별 변화를 볼 수 있습니다. "
                        "사용자가 동/호를 알려주지 않았다면 공시가격 변화는 확인할 수 없다고 답하거나 동/호를 물어보세요."
                    ],
                    "unit_count": len(units),
                    "sample_units": sample,
                }
        return {"status": "no_data", "notes": ["브이월드에 이 단지의 공시가격 데이터가 없습니다."]}

    items = await official_price_service.fetch_price_items(pnu, dong_nm=dong, ho_nm=ho)
    if items is None:
        return {"status": "error", "notes": ["공시가격 API 호출에 실패했습니다."]}
    by_year: dict[int, dict] = {}
    for raw in items:
        normalized, _ = normalize_official_price_item(raw)
        if normalized:
            by_year[normalized["stdr_year"]] = normalized
    if not by_year:
        return {"status": "no_data", "notes": [f"{dong} {ho}의 공시가격 데이터가 없습니다."]}

    history, prev = [], None
    for year in sorted(by_year):
        price = by_year[year]["public_price"]
        history.append({"year": year, "price": price, "change_pct": stats.pct_change(prev, price)})
        prev = price
    return {
        "status": "ok",
        "unit": "원",
        "dong": dong,
        "ho": ho,
        "used_saved_preference": used_preferred,
        "history": history,
        "notes": ["공시가격은 매년 1월 1일 기준 정부 산정값이며 실거래가와 다릅니다."],
    }


async def describe_coverage(ctx: AnalysisContext) -> dict:
    """에이전트 시스템 프롬프트에 넣을 '이 단지에 어떤 데이터가 언제까지 있는지' 요약 (기간을 임의로 확정하지 않기 위함)."""
    cid = ctx.complex.kapt_code

    async def _range(model, extra=None):
        key = cast(model.deal_year, Integer) * 100 + cast(model.deal_month, Integer)
        stmt = select(func.count(), func.min(key), func.max(key)).where(of_complex(model, cid))
        if extra is not None:
            stmt = stmt.where(extra)
        count, lo, hi = (await ctx.db.execute(stmt)).one()
        return {"count": count, "from": f"{lo // 100}-{lo % 100:02d}" if lo else None, "to": f"{hi // 100}-{hi % 100:02d}" if hi else None}

    sale = await _range(SaleTransaction)
    jeonse = await _range(RentTransaction, RentTransaction.monthly_rent == 0)
    wolse = await _range(RentTransaction, RentTransaction.monthly_rent > 0)
    areas_stmt = select(SaleTransaction.exclu_use_ar).where(of_complex(SaleTransaction, cid)).distinct()
    rent_areas_stmt = select(RentTransaction.exclu_use_ar).where(of_complex(RentTransaction, cid)).distinct()
    areas = {
        round(float(a), 2)
        for a in [*(await ctx.db.execute(areas_stmt)).scalars(), *(await ctx.db.execute(rent_areas_stmt)).scalars()]
        if a is not None
    }
    return {"sale": sale, "jeonse": jeonse, "wolse": wolse, "areas": sorted(areas)}
