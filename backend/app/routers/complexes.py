from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import Date, Integer, cast, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user
from app.collection.parsing import normalize_official_price_item
from app.db.models import Complex, RentTransaction, SaleTransaction, User, UserFavoriteComplex
from app.db.queries import of_complex
from app.db.session import get_db
from app.services import official_price_service

router = APIRouter(prefix="/api", tags=["complexes"])

_PERIOD_MONTHS = {
    "최근 6개월": 6,
    "최근 1년": 12,
    "최근 3년": 36,
    "최근 5년": 60,
    "최근 10년": 120,
}
_PERIOD_PATTERN = "^(최근 6개월|최근 1년|최근 3년|최근 5년|최근 10년|전체)$"


def _period_cutoff_key(period: str) -> int | None:
    """period를 (연*100+월) 형태의 컷오프 키로 변환한다. '전체'는 필터 없음(None)."""
    months = _PERIOD_MONTHS.get(period)
    if months is None:
        return None
    today = date.today()
    total_months = today.year * 12 + (today.month - 1) - (months - 1)
    year, month = divmod(total_months, 12)
    return year * 100 + (month + 1)


def _apply_period_filter(stmt, period: str, year_col, month_col):
    cutoff = _period_cutoff_key(period)
    if cutoff is None:
        return stmt
    return stmt.where(cast(year_col, Integer) * 100 + cast(month_col, Integer) >= cast(cutoff, Integer))


def _apply_area_filter(stmt, area: float | None, area_col):
    if area is None:
        return stmt
    return stmt.where(area_col == Decimal(str(round(area, 2))))


_FINE_PERIODS = {"최근 6개월"}


def _rent_amount_col(deal_type: str, metric: str | None):
    """월세는 보증금/월세 중 metric으로 고른 쪽을, 전세는 항상 보증금을 집계한다."""
    if deal_type == "월세" and metric == "deposit":
        return RentTransaction.deposit
    return RentTransaction.deposit if deal_type == "전세" else RentTransaction.monthly_rent


def _week_bucket(year_col, month_col, day_col):
    """조회 기간이 짧을 때(3/6개월) 월별 집계는 점이 너무 적어 주 단위로 더 촘촘하게 묶는다."""
    deal_date = func.make_date(cast(year_col, Integer), cast(month_col, Integer), cast(day_col, Integer))
    return cast(func.date_trunc("week", deal_date), Date)


def _complex_out(c: Complex) -> dict:
    return {
        "id": c.kapt_code,
        "name": c.name,
        "address": c.address,
        "roadAddress": c.road_address,
        "households": c.households,
        "builtDate": c.built_date.isoformat() if c.built_date else None,
        "sigunguCode": c.sigungu_code,
        "bjdCode": c.bjd_code,
        "saleType": c.sale_type,
    }


@router.get("/complexes/search")
async def search_complexes(
    q: str = "",
    sigungu_code: str | None = None,
    sigungu_prefix: str | None = None,
    limit: int = 20,
    db: AsyncSession = Depends(get_db),
) -> dict:
    limit = min(max(limit, 1), 1000)
    stmt = select(Complex).order_by(Complex.name).limit(limit)
    if q:
        stmt = stmt.where(Complex.name.ilike(f"%{q}%"))
    if sigungu_code:
        stmt = stmt.where(Complex.sigungu_code == sigungu_code)
    elif sigungu_prefix:
        stmt = stmt.where(Complex.sigungu_code.like(f"{sigungu_prefix}%"))
    result = await db.execute(stmt)
    return {"items": [_complex_out(c) for c in result.scalars().all()]}


@router.get("/complexes/favorites")
async def list_favorites(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    stmt = (
        select(Complex)
        .join(UserFavoriteComplex, UserFavoriteComplex.complex_id == Complex.kapt_code)
        .where(UserFavoriteComplex.user_id == user.id)
        .order_by(UserFavoriteComplex.created_at)
    )
    result = await db.execute(stmt)
    items = [_complex_out(c) for c in result.scalars().all()]
    return {"count": len(items), "items": items, "activeComplexId": user.last_active_complex}


class FavoriteBody(BaseModel):
    complexId: str


@router.post("/complexes/favorites", status_code=status.HTTP_201_CREATED)
async def add_favorite(
    body: FavoriteBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    complex_row = await db.get(Complex, body.complexId)
    if complex_row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "COMPLEX_NOT_FOUND", "message": "단지를 찾을 수 없습니다."})
    existing = await db.get(UserFavoriteComplex, {"user_id": user.id, "complex_id": body.complexId})
    if existing is None:
        db.add(UserFavoriteComplex(user_id=user.id, complex_id=body.complexId))
        await db.commit()
    return await list_favorites(user=user, db=db)


@router.delete("/complexes/favorites/{complex_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_favorite(
    complex_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> None:
    await db.execute(
        delete(UserFavoriteComplex).where(
            UserFavoriteComplex.user_id == user.id, UserFavoriteComplex.complex_id == complex_id
        )
    )
    await db.commit()


class ActiveComplexBody(BaseModel):
    complexId: str


@router.patch("/session/active-complex")
async def set_active_complex(
    body: ActiveComplexBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    complex_row = await db.get(Complex, body.complexId)
    if complex_row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "COMPLEX_NOT_FOUND", "message": "단지를 찾을 수 없습니다."})
    user.last_active_complex = body.complexId
    await db.commit()
    return {"activeComplexId": body.complexId}


@router.get("/complexes/{complex_id}")
async def get_complex(complex_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    complex_row = await db.get(Complex, complex_id)
    if complex_row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "COMPLEX_NOT_FOUND", "message": "단지를 찾을 수 없습니다."})
    return _complex_out(complex_row)


@router.get("/complexes/{complex_id}/areas")
async def get_areas(complex_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """해당 단지의 매매/전월세 실거래에 실제로 존재하는 전용면적만, 소수점 둘째 자리까지 그대로 반환한다."""
    sale_stmt = select(SaleTransaction.exclu_use_ar).where(
        of_complex(SaleTransaction, complex_id), SaleTransaction.exclu_use_ar.isnot(None)
    )
    rent_stmt = select(RentTransaction.exclu_use_ar).where(
        of_complex(RentTransaction, complex_id), RentTransaction.exclu_use_ar.isnot(None)
    )
    sale_areas = (await db.execute(sale_stmt)).scalars().all()
    rent_areas = (await db.execute(rent_stmt)).scalars().all()
    areas = sorted({round(float(a), 2) for a in (*sale_areas, *rent_areas)})
    return {"areas": areas}


@router.get("/complexes/{complex_id}/transactions")
async def get_transactions(
    complex_id: str,
    deal_type: str = Query("매매", pattern="^(매매|전세|월세)$"),
    area: float | None = None,
    period: str = Query("전체", pattern=_PERIOD_PATTERN),
    sort: str = Query("계약일 최신순", pattern="^(계약일 최신순|거래금액 높은순|전용면적순)$"),
    page: int = 1,
    size: int = 20,
    db: AsyncSession = Depends(get_db),
) -> dict:
    if deal_type == "매매":
        base_stmt = select(SaleTransaction).where(of_complex(SaleTransaction, complex_id))
        base_stmt = _apply_period_filter(base_stmt, period, SaleTransaction.deal_year, SaleTransaction.deal_month)
        base_stmt = _apply_area_filter(base_stmt, area, SaleTransaction.exclu_use_ar)
        total = (await db.execute(select(func.count()).select_from(base_stmt.subquery()))).scalar_one()

        stmt = base_stmt
        if sort == "거래금액 높은순":
            stmt = stmt.order_by(SaleTransaction.deal_amount.desc())
        elif sort == "전용면적순":
            stmt = stmt.order_by(SaleTransaction.exclu_use_ar.desc())
        else:
            stmt = stmt.order_by(
                SaleTransaction.deal_year.desc(), SaleTransaction.deal_month.desc(), SaleTransaction.deal_day.desc()
            )
        stmt = stmt.offset((page - 1) * size).limit(size)
        rows = (await db.execute(stmt)).scalars().all()
        items = [
            {
                "date": f"{r.deal_year:04d}-{r.deal_month:02d}-{r.deal_day:02d}",
                "type": "매매",
                "area": float(r.exclu_use_ar) if r.exclu_use_ar is not None else None,
                "floor": r.floor,
                "deposit": None,
                "rent": None,
                "amount": r.deal_amount,
                "dealingType": r.dealing_gbn,
                # cdealType은 국토부 API가 해제된 거래에만 "O"를 채워 보내는 필드라
                # 값이 없는 것 자체가 "해제 아님"이라는 뜻이다(추정이 아님).
                "cancelled": r.cdeal_type == "O",
                "cancelledDate": r.cdeal_day,
                "contractType": None,
                "contractTerm": None,
            }
            for r in rows
        ]
    else:
        base_stmt = select(RentTransaction).where(of_complex(RentTransaction, complex_id))
        base_stmt = (
            base_stmt.where(RentTransaction.monthly_rent == 0)
            if deal_type == "전세"
            else base_stmt.where(RentTransaction.monthly_rent > 0)
        )
        base_stmt = _apply_period_filter(base_stmt, period, RentTransaction.deal_year, RentTransaction.deal_month)
        base_stmt = _apply_area_filter(base_stmt, area, RentTransaction.exclu_use_ar)
        total = (await db.execute(select(func.count()).select_from(base_stmt.subquery()))).scalar_one()

        stmt = base_stmt
        if sort == "거래금액 높은순":
            amount_col = RentTransaction.deposit if deal_type == "전세" else RentTransaction.monthly_rent
            stmt = stmt.order_by(amount_col.desc())
        elif sort == "전용면적순":
            stmt = stmt.order_by(RentTransaction.exclu_use_ar.desc())
        else:
            stmt = stmt.order_by(
                RentTransaction.deal_year.desc(), RentTransaction.deal_month.desc(), RentTransaction.deal_day.desc()
            )
        stmt = stmt.offset((page - 1) * size).limit(size)
        rows = (await db.execute(stmt)).scalars().all()
        items = [
            {
                "date": f"{r.deal_year:04d}-{r.deal_month:02d}-{r.deal_day:02d}",
                "type": deal_type,
                "area": float(r.exclu_use_ar) if r.exclu_use_ar is not None else None,
                "floor": r.floor,
                "deposit": r.deposit,
                "rent": r.monthly_rent or None,
                "amount": None,
                "dealingType": None,
                "cancelled": False,
                "cancelledDate": None,
                "contractType": r.contract_type,
                "contractTerm": r.contract_term,
            }
            for r in rows
        ]
    return {"items": items, "page": page, "size": size, "total": total}


@router.get("/complexes/{complex_id}/stats")
async def get_stats(
    complex_id: str,
    deal_type: str = Query("매매", pattern="^(매매|전세|월세)$"),
    area: float | None = None,
    period: str = Query("전체", pattern=_PERIOD_PATTERN),
    metric: str | None = Query(None, pattern="^(deposit|rent)$"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if deal_type == "매매":
        amount_col = SaleTransaction.deal_amount
        stmt = select(
            func.avg(amount_col),
            func.percentile_cont(0.5).within_group(amount_col),
            func.max(amount_col),
            func.min(amount_col),
            func.count(),
        ).where(of_complex(SaleTransaction, complex_id))
        stmt = _apply_period_filter(stmt, period, SaleTransaction.deal_year, SaleTransaction.deal_month)
        stmt = _apply_area_filter(stmt, area, SaleTransaction.exclu_use_ar)
    else:
        amount_col = _rent_amount_col(deal_type, metric)
        stmt = select(
            func.avg(amount_col),
            func.percentile_cont(0.5).within_group(amount_col),
            func.max(amount_col),
            func.min(amount_col),
            func.count(),
        ).where(of_complex(RentTransaction, complex_id))
        stmt = stmt.where(RentTransaction.monthly_rent == 0) if deal_type == "전세" else stmt.where(
            RentTransaction.monthly_rent > 0
        )
        stmt = _apply_period_filter(stmt, period, RentTransaction.deal_year, RentTransaction.deal_month)
        stmt = _apply_area_filter(stmt, area, RentTransaction.exclu_use_ar)

    avg_v, median_v, max_v, min_v, count_v = (await db.execute(stmt)).one()
    return {
        "dealType": deal_type,
        "count": count_v,
        "avg": round(float(avg_v), 1) if avg_v is not None else None,
        "median": round(float(median_v), 1) if median_v is not None else None,
        "max": int(max_v) if max_v is not None else None,
        "min": int(min_v) if min_v is not None else None,
    }


@router.get("/complexes/{complex_id}/monthly")
async def get_monthly_series(
    complex_id: str,
    deal_type: str = Query("매매", pattern="^(매매|전세|월세)$"),
    area: float | None = None,
    period: str = Query("전체", pattern=_PERIOD_PATTERN),
    metric: str | None = Query(None, pattern="^(deposit|rent)$"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """평균가 + 거래량 시계열. price-history/volume 둘 다 이 한 엔드포인트로 합쳤다
    (프론트가 두 번 호출하던 것을 한 번으로 — 실제 집계 쿼리가 완전히 같아서).
    조회 기간이 3/6개월처럼 짧으면 월별 집계로는 점이 너무 적어 주 단위로 묶는다."""
    fine = period in _FINE_PERIODS
    if deal_type == "매매":
        bucket = _week_bucket(SaleTransaction.deal_year, SaleTransaction.deal_month, SaleTransaction.deal_day)
        group_cols = (bucket,) if fine else (SaleTransaction.deal_year, SaleTransaction.deal_month)
        amount_col = SaleTransaction.deal_amount
        avg_day = func.avg(SaleTransaction.deal_day)
        stmt = (
            select(*group_cols, func.avg(amount_col), func.count(), func.max(amount_col), func.min(amount_col), avg_day)
            .where(of_complex(SaleTransaction, complex_id))
            .group_by(*group_cols)
            .order_by(*group_cols)
        )
        stmt = _apply_period_filter(stmt, period, SaleTransaction.deal_year, SaleTransaction.deal_month)
        stmt = _apply_area_filter(stmt, area, SaleTransaction.exclu_use_ar)
    else:
        amount_col = _rent_amount_col(deal_type, metric)
        bucket = _week_bucket(RentTransaction.deal_year, RentTransaction.deal_month, RentTransaction.deal_day)
        group_cols = (bucket,) if fine else (RentTransaction.deal_year, RentTransaction.deal_month)
        avg_day = func.avg(RentTransaction.deal_day)
        stmt = (
            select(*group_cols, func.avg(amount_col), func.count(), func.max(amount_col), func.min(amount_col), avg_day)
            .where(of_complex(RentTransaction, complex_id))
            .group_by(*group_cols)
            .order_by(*group_cols)
        )
        stmt = stmt.where(RentTransaction.monthly_rent == 0) if deal_type == "전세" else stmt.where(
            RentTransaction.monthly_rent > 0
        )
        stmt = _apply_period_filter(stmt, period, RentTransaction.deal_year, RentTransaction.deal_month)
        stmt = _apply_area_filter(stmt, area, RentTransaction.exclu_use_ar)

    rows = (await db.execute(stmt)).all()
    if fine:
        points = [
            {
                "month": f"{week_start.month:02d}.{week_start.day:02d}",
                "date": week_start.isoformat(),
                "avgAmount": round(float(avg), 1),
                "volume": cnt,
                "max": int(mx),
                "min": int(mn),
            }
            for week_start, avg, cnt, mx, mn, _avg_day in rows
        ]
    else:
        # 평균점의 x좌표를 매달 1일로 고정하면, 거래가 월말에 몰린 달에서 실거래 산점도와
        # 동떨어져 보인다 (특히 거래량이 적을 때 두드러짐). 그 달 실거래일의 평균으로 대신한다.
        points = [
            {
                "month": f"{y % 100:02d}.{m:02d}",
                "date": date(y, m, round(float(avg_d))).isoformat(),
                "avgAmount": round(float(avg), 1),
                "volume": cnt,
                "max": int(mx),
                "min": int(mn),
            }
            for y, m, avg, cnt, mx, mn, avg_d in rows
        ]
    return {"dealType": deal_type, "points": points}


def _official_price_pnu_or_422(c: Complex) -> str:
    pnu = official_price_service.derive_pnu(c.bjd_code, c.address)
    if pnu is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "PNU_UNAVAILABLE",
                "message": "이 단지는 주소 정보가 없어 공시가격을 조회할 수 없습니다. 관리자에게 단지 기본정보 수집을 요청하세요.",
            },
        )
    return pnu


@router.get("/complexes/{complex_id}/official-price/units")
async def get_official_price_units(complex_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """공시가격이 매겨진 동/호 목록을 브이월드 API에서 바로 조회한다(DB에 저장하지 않음).
    모든 연도를 다 뒤지면 너무 느려서, 데이터가 있는 가장 최근 연도 하나만 기준으로 동/호를 나열한다."""
    complex_row = await db.get(Complex, complex_id)
    if complex_row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "COMPLEX_NOT_FOUND", "message": "단지를 찾을 수 없습니다."})
    pnu = _official_price_pnu_or_422(complex_row)

    today = date.today()
    items: list[dict] | None = []
    year_used: int | None = None
    for year in range(today.year, today.year - 6, -1):
        items = await official_price_service.fetch_price_items(pnu, std_year=str(year))
        if items is None:
            raise HTTPException(
                status.HTTP_502_BAD_GATEWAY,
                detail={"code": "OFFICIAL_PRICE_API_ERROR", "message": "공시가격 조회에 실패했습니다."},
            )
        if items:
            year_used = year
            break

    units: dict[tuple[str, str], float | None] = {}
    for raw in items or []:
        normalized, _ = normalize_official_price_item(raw)
        if normalized is None:
            continue
        units[(normalized["dong_nm"], normalized["ho_nm"])] = normalized["exclu_use_ar"]

    return {
        "year": year_used,
        "units": [{"dongNm": d, "hoNm": h, "excluUseAr": a} for (d, h), a in sorted(units.items())],
    }


@router.get("/complexes/{complex_id}/official-price/history")
async def get_official_price_history(
    complex_id: str, dong: str, ho: str, db: AsyncSession = Depends(get_db)
) -> dict:
    """선택한 동/호의 연도별 공시가격 내역을 브이월드 API에서 바로 조회한다.
    같은 동/호 안에서만 비교 가능한 값이라 전년 대비 변동률을 계산한다."""
    complex_row = await db.get(Complex, complex_id)
    if complex_row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "COMPLEX_NOT_FOUND", "message": "단지를 찾을 수 없습니다."})
    pnu = _official_price_pnu_or_422(complex_row)

    items = await official_price_service.fetch_price_items(pnu, dong_nm=dong, ho_nm=ho)
    if items is None:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            detail={"code": "OFFICIAL_PRICE_API_ERROR", "message": "공시가격 조회에 실패했습니다."},
        )

    by_year: dict[int, dict] = {}
    for raw in items:
        normalized, _ = normalize_official_price_item(raw)
        if normalized is None:
            continue
        by_year[normalized["stdr_year"]] = normalized  # 같은 연도가 중복되면 마지막 값으로 덮어씀

    history: list[dict] = []
    prev_price: int | None = None
    for year in sorted(by_year):
        normalized = by_year[year]
        price = normalized["public_price"]
        change_pct = round((price - prev_price) / prev_price * 100, 1) if prev_price else None
        history.append({"year": str(year), "dongNm": dong, "hoNm": ho, "value": price, "changePct": change_pct})
        prev_price = price

    return {"history": history}


@router.get("/complexes/{complex_id}/official-price/preferred-unit")
async def get_preferred_unit(
    complex_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    """사용자가 이 단지에 대해 저장해 둔 선호 동/호. 저장한 적 없으면 둘 다 null."""
    fav = await db.get(UserFavoriteComplex, {"user_id": user.id, "complex_id": complex_id})
    return {"dongNm": fav.preferred_dong if fav else None, "hoNm": fav.preferred_ho if fav else None}


class PreferredUnitBody(BaseModel):
    dongNm: str
    hoNm: str


@router.put("/complexes/{complex_id}/official-price/preferred-unit")
async def set_preferred_unit(
    complex_id: str,
    body: PreferredUnitBody,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    fav = await db.get(UserFavoriteComplex, {"user_id": user.id, "complex_id": complex_id})
    if fav is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "COMPLEX_NOT_FAVORITED", "message": "즐겨찾기에 추가된 단지만 선호 동·호를 저장할 수 있습니다."},
        )
    fav.preferred_dong = body.dongNm
    fav.preferred_ho = body.hoNm
    await db.commit()
    return {"dongNm": body.dongNm, "hoNm": body.hoNm}
