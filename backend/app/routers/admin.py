import time
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import Date, Integer, cast, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app import errors
from app.auth.deps import require_admin
from app.collection import cleanup, pipeline
from app.collection.pipeline import PipelineError
from app.db.models import (
    Apartment,
    CollectionJob,
    Complex,
    GuestAnalysisCall,
    RentTransaction,
    SaleTransaction,
    User,
    UserFavoriteComplex,
)
from app.db.session import get_db
from app.services import (
    apartment_info_service,
    apartment_rent_service,
    apartment_sale_service,
    complex_service,
    official_price_service,
)

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


# ---------- 데이터 현황 ----------
def _dataset_range(ym: int | None) -> str | None:
    if ym is None:
        return None
    return f"{ym // 100}-{ym % 100}"


@router.get("/datasets")
async def get_datasets(db: AsyncSession = Depends(get_db)) -> dict:
    # deal_year/deal_month를 문자열로 이어붙여 min/max를 구하면 "2026-12" < "2026-9"로 사전식
    # 비교돼 범위가 틀어진다("9" > "1"). 반드시 숫자(연*100+월)로 비교해야 한다.
    sale_ym = cast(SaleTransaction.deal_year, Integer) * 100 + SaleTransaction.deal_month
    sale_count, sale_min, sale_max = (
        await db.execute(select(func.count(), func.min(sale_ym), func.max(sale_ym)))
    ).one()
    rent_ym = cast(RentTransaction.deal_year, Integer) * 100 + RentTransaction.deal_month
    rent_count, rent_min, rent_max = (
        await db.execute(select(func.count(), func.min(rent_ym), func.max(rent_ym)))
    ).one()
    complex_count = (await db.execute(select(func.count()).select_from(Complex))).scalar_one()

    def last_collected(kind: str):
        return select(func.max(CollectionJob.responded_at)).where(
            CollectionJob.kind == kind, CollectionJob.state.in_(("success", "warning"))
        )

    sale_last = (await db.execute(last_collected("sale"))).scalar_one()
    rent_last = (await db.execute(last_collected("rent"))).scalar_one()
    complex_last = (
        await db.execute(
            select(func.max(CollectionJob.responded_at)).where(
                CollectionJob.kind.in_(("complex_list", "complex_info")),
                CollectionJob.state.in_(("success", "warning")),
            )
        )
    ).scalar_one()

    return {
        "sale": {
            "storedCount": sale_count,
            "rangeFrom": _dataset_range(sale_min),
            "rangeTo": _dataset_range(sale_max),
            "lastCollectedAt": sale_last,
        },
        "rent": {
            "storedCount": rent_count,
            "rangeFrom": _dataset_range(rent_min),
            "rangeTo": _dataset_range(rent_max),
            "lastCollectedAt": rent_last,
        },
        "complex": {"storedCount": complex_count, "lastCollectedAt": complex_last},
    }


# ---------- 매매/전월세 실거래가 지역별 수집 현황 (수집 화면의 시작월 자동 채움용) ----------
@router.get("/sale-coverage")
async def get_sale_coverage(lawd_cd: str, db: AsyncSession = Depends(get_db)) -> dict:
    latest = (
        await db.execute(
            select(func.max(SaleTransaction.deal_year * 100 + SaleTransaction.deal_month)).where(
                SaleTransaction.sgg_cd == lawd_cd
            )
        )
    ).scalar_one()
    return {"latestYm": f"{latest:06d}" if latest is not None else None}


@router.get("/rent-coverage")
async def get_rent_coverage(lawd_cd: str, db: AsyncSession = Depends(get_db)) -> dict:
    latest = (
        await db.execute(
            select(func.max(RentTransaction.deal_year * 100 + RentTransaction.deal_month)).where(
                RentTransaction.sgg_cd == lawd_cd
            )
        )
    ).scalar_one()
    return {"latestYm": f"{latest:06d}" if latest is not None else None}


# ---------- 지역별 수집 현황 (수집 현황 지도/표) ----------
# 지금은 서울만 수집하지만, 접두사만 바꾸면 다른 시도에도 그대로 쓸 수 있다.
COVERAGE_SIDO_PREFIX = "11"


def _job_sgg(job: CollectionJob) -> str | None:
    p = job.request_params or {}
    return p.get("lawd_cd") or p.get("sigungu_code") or p.get("sgg_cd")


def _ym(year: int, month: int) -> str:
    return f"{year:04d}{month:02d}"


@router.get("/coverage/summary")
async def get_coverage_summary(db: AsyncSession = Depends(get_db)) -> dict:
    """시군구별로 DB에 실제 저장된 데이터와 마지막 수집 시도를 한 번에 돌려준다."""
    today = date.today()
    to_ym = today.year * 100 + today.month

    result: dict[str, dict] = {}

    def entry(code: str) -> dict:
        return result.setdefault(code, {"sggCd": code})

    for key, table in (("sale", SaleTransaction), ("rent", RentTransaction)):
        # deal_year는 SMALLINT라 그대로 100을 곱하면 PostgreSQL에서 smallint 범위를 넘어 오류가 난다.
        ym = cast(table.deal_year, Integer) * 100 + table.deal_month
        rows = (
            await db.execute(
                select(
                    table.sgg_cd,
                    func.count(),
                    func.min(ym),
                    func.max(ym),
                    func.max(table.collected_at),
                    func.sum((Apartment.complex_id.is_(None)).cast(Integer)),
                )
                .select_from(table)
                .join(Apartment, Apartment.id == table.apartment_id)
                .where(table.sgg_cd.like(f"{COVERAGE_SIDO_PREFIX}%"))
                .group_by(table.sgg_cd)
            )
        ).all()
        for code, count, lo, hi, last, unmatched in rows:
            entry(code)[key] = {
                "storedCount": count,
                "rangeFrom": _ym(lo // 100, lo % 100),
                "rangeTo": _ym(hi // 100, hi % 100),
                "lastCollectedAt": last,
                "unmatchedCount": int(unmatched or 0),
            }

    for code, count, last, missing_info in (
        await db.execute(
            select(
                Complex.sigungu_code,
                func.count(),
                func.max(Complex.collected_at),
                # 단지목록(complex_list)만 수집되고 단지 기본정보(complex_info)는 아직 수집 안 된 단지 수.
                # raw_basic은 기본정보 수집이 성공했을 때만 채워진다(app/routers/complexes.py의 missing_info와 동일 기준).
                func.sum(Complex.raw_basic.is_(None).cast(Integer)),
            )
            .where(Complex.sigungu_code.like(f"{COVERAGE_SIDO_PREFIX}%"))
            .group_by(Complex.sigungu_code)
        )
    ).all():
        entry(code)["complex"] = {
            "storedCount": count,
            "lastCollectedAt": last,
            "missingInfoCount": int(missing_info or 0),
        }

    # 시군구/종류별 가장 최근 수집 시도. 데이터가 없어도 '시도했지만 실패' 를 알 수 있다.
    region = pipeline.job_region_expr()
    kind_group = {"sale": "sale", "rent": "rent", "complex_list": "complex", "rematch": None}
    latest = (
        await db.execute(
            select(region, CollectionJob.kind, CollectionJob.state, CollectionJob.requested_at)
            .where(CollectionJob.kind.in_(("sale", "rent", "complex_list")), region.like(f"{COVERAGE_SIDO_PREFIX}%"))
            .distinct(region, CollectionJob.kind)
            .order_by(region, CollectionJob.kind, CollectionJob.requested_at.desc())
        )
    ).all()
    for code, kind, state, requested_at in latest:
        group = kind_group[kind]
        entry(code).setdefault(group, {"storedCount": 0, "lastCollectedAt": None})["lastJob"] = {
            "state": state,
            "requestedAt": requested_at,
        }

    return {
        "sidoPrefix": COVERAGE_SIDO_PREFIX,
        "toYm": f"{to_ym:06d}",
        "districts": sorted(result.values(), key=lambda d: d["sggCd"]),
    }


@router.get("/coverage/{sgg_cd}/months")
async def get_coverage_months(sgg_cd: str, db: AsyncSession = Depends(get_db)) -> dict:
    """한 시군구의 월별 저장 건수. 프런트가 최소~최대월 사이의 빈 달을 찾아 표시한다."""

    async def monthly(table) -> list[dict]:
        ym = cast(table.deal_year, Integer) * 100 + table.deal_month
        rows = (
            await db.execute(
                select(ym, func.count(), func.max(table.collected_at))
                .where(table.sgg_cd == sgg_cd)
                .group_by(ym)
                .order_by(ym)
            )
        ).all()
        return [{"ym": f"{v:06d}", "count": c, "lastCollectedAt": last} for v, c, last in rows]

    return {"sggCd": sgg_cd, "sale": await monthly(SaleTransaction), "rent": await monthly(RentTransaction)}


# ---------- 수집 이력 ----------
@router.get("/jobs")
async def get_jobs(
    kind: str | None = None,
    state: str | None = None,
    sgg: str | None = None,
    page: int = 1,
    size: int = 20,
    db: AsyncSession = Depends(get_db),
) -> dict:
    jobs = await pipeline.list_jobs(db, kind=kind, state=state, sgg=sgg, page=page, size=size)
    return {
        "items": [
            {
                "id": j.id,
                "kind": j.kind,
                "method": j.method,
                "state": j.state,
                "sggCd": _job_sgg(j),
                "dealYmd": (j.request_params or {}).get("deal_ymd"),
                "httpStatus": j.http_status,
                "requestedCount": j.requested_count,
                "addedCount": j.added_count,
                "updatedCount": j.updated_count,
                "failedCount": j.failed_count,
                "durationMs": j.duration_ms,
                "requestedAt": j.requested_at,
                "respondedAt": j.responded_at,
            }
            for j in jobs
        ]
    }


@router.get("/jobs/{job_id}")
async def get_job_detail(job_id: int, db: AsyncSession = Depends(get_db)) -> dict:
    job = await db.get(CollectionJob, job_id)
    if job is None:
        raise errors.job_not_found()
    return {
        "id": job.id,
        "kind": job.kind,
        "method": job.method,
        "state": job.state,
        "requestParams": job.request_params,
        "httpStatus": job.http_status,
        "requestedCount": job.requested_count,
        "addedCount": job.added_count,
        "updatedCount": job.updated_count,
        "failedCount": job.failed_count,
        "errorTitle": job.error_title,
        "errorDetail": job.error_detail,
        "rawResponse": job.raw_response,
        "requestedAt": job.requested_at,
        "respondedAt": job.responded_at,
        "durationMs": job.duration_ms,
    }


# ---------- 데이터 수집 (call -> apply) ----------
class CollectCallBody(BaseModel):
    params: dict


@router.post("/collect/{kind}/call")
async def collect_call(kind: str, body: CollectCallBody, db: AsyncSession = Depends(get_db)) -> dict:
    try:
        job = await pipeline.call(db, kind=kind, params=body.params, method="수동")
    except PipelineError as exc:
        raise errors.invalid_kind(str(exc)) from exc

    return {
        "jobId": job.id,
        "state": job.state,
        "httpStatus": job.http_status,
        "requestedCount": job.requested_count,
        # rematch는 parsed_items 한 건이 (아파트명,법정동,지번) 조합 하나를 뜻해서 실제로
        # 영향받는 거래 행 수와 다르다 - 사용자에게는 행 수(requested_count)가 더 의미 있다.
        "previewCount": job.requested_count if kind == "rematch" else len(job.parsed_items or []),
        "failedCount": job.failed_count,
        "errorTitle": job.error_title,
        "errorDetail": job.error_detail,
        "samplePreview": (job.parsed_items or [])[:5],
        # 같은 조건의 만료되지 않은 미리보기를 재사용해, 외부 API를 다시 부르지 않았다는 표시.
        "reused": getattr(job, "reused", False),
    }


class CollectApplyBody(BaseModel):
    jobId: int


@router.post("/collect/apply")
async def collect_apply(body: CollectApplyBody, db: AsyncSession = Depends(get_db)) -> dict:
    try:
        job = await pipeline.apply(db, job_id=body.jobId)
    except PipelineError as exc:
        raise errors.apply_failed(str(exc)) from exc

    return {
        "jobId": job.id,
        "state": job.state,
        "addedCount": job.added_count,
        "updatedCount": job.updated_count,
        "failedCount": job.failed_count,
    }


# ---------- 데이터 정리 (구 단위, 매칭 안 된 데이터 삭제 - 관리자가 직접 확정) ----------
@router.post("/cleanup/{sgg_cd}/preview")
async def cleanup_preview(sgg_cd: str, db: AsyncSession = Depends(get_db)) -> dict:
    try:
        return await cleanup.preview(db, sgg_cd=sgg_cd)
    except cleanup.CleanupError as exc:
        raise errors.cleanup_blocked(str(exc)) from exc


@router.post("/cleanup/{sgg_cd}/confirm")
async def cleanup_confirm(sgg_cd: str, db: AsyncSession = Depends(get_db)) -> dict:
    try:
        job = await cleanup.confirm(db, sgg_cd=sgg_cd, method="수동")
    except cleanup.CleanupError as exc:
        raise errors.cleanup_blocked(str(exc)) from exc

    return {
        "jobId": job.id,
        "state": job.state,
        "deletedApartmentCount": job.updated_count,
        "deletedTransactionCount": job.added_count,
    }


# ---------- API 관리 ----------
@router.get("/external-apis")
async def get_external_apis(db: AsyncSession = Depends(get_db)) -> dict:
    stmt = select(
        CollectionJob.kind,
        func.count(),
        func.sum(CollectionJob.state.in_(("success", "warning")).cast(Integer)),
        func.avg(CollectionJob.duration_ms),
        func.max(CollectionJob.responded_at),
    ).group_by(CollectionJob.kind)
    rows = (await db.execute(stmt)).all()
    apis = []
    for kind, total, success, avg_ms, last_called in rows:
        apis.append(
            {
                "kind": kind,
                "totalCalls": total,
                "successCalls": int(success or 0),
                "failedCalls": total - int(success or 0),
                "avgLatencyMs": round(float(avg_ms), 1) if avg_ms is not None else None,
                "lastCalledAt": last_called,
            }
        )
    return {"apis": apis}


@router.post("/external-apis/{kind}/test")
async def test_external_api(kind: str) -> dict:
    started = time.monotonic()
    if kind == "sale":
        result = await apartment_sale_service.get_apartment_sales("11680", "202409", 1, 1)
    elif kind == "rent":
        result = await apartment_rent_service.get_apartment_rents("11680", "202409", 1, 1)
    elif kind == "complex_list":
        result = await complex_service.get_apartment_complexes("11680", 1, 1)
    elif kind == "complex_info":
        result = await apartment_info_service.get_apartment_info("A10027875")
    elif kind == "official_price":
        result = await official_price_service.get_official_price(pnu="1165010100104240028")
    else:
        raise errors.invalid_kind(f"알 수 없는 kind: {kind}")

    latency_ms = int((time.monotonic() - started) * 1000)
    return {"kind": kind, "ok": bool(result.get("ok")), "httpStatus": result.get("status_code"), "latencyMs": latency_ms}


# ---------- 사용자 관리 ----------
@router.get("/users/summary")
async def get_users_summary(db: AsyncSession = Depends(get_db)) -> dict:
    total_users = (await db.execute(select(func.count()).select_from(User))).scalar_one()
    admin_users = (
        await db.execute(select(func.count()).select_from(User).where(User.role == "admin"))
    ).scalar_one()

    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    guest_calls_today = (
        await db.execute(
            select(func.count()).select_from(GuestAnalysisCall).where(GuestAnalysisCall.created_at >= today_start)
        )
    ).scalar_one()
    guest_active_recent = (
        await db.execute(
            select(func.count(func.distinct(GuestAnalysisCall.ip_hash))).where(
                GuestAnalysisCall.created_at >= now - timedelta(days=2)
            )
        )
    ).scalar_one()
    new_users_7d = (
        await db.execute(select(func.count()).select_from(User).where(User.created_at >= now - timedelta(days=7)))
    ).scalar_one()

    return {
        "totalUsers": total_users,
        "adminUsers": admin_users,
        "guestCallsToday": guest_calls_today,
        "guestActiveRecent": guest_active_recent,
        "newUsers7d": new_users_7d,
    }


@router.get("/users")
async def get_users(
    q: str | None = None,
    role: str | None = None,
    page: int = 1,
    size: int = 50,
    db: AsyncSession = Depends(get_db),
) -> dict:
    stmt = (
        select(User, func.count(UserFavoriteComplex.complex_id), Complex.name)
        .outerjoin(UserFavoriteComplex, UserFavoriteComplex.user_id == User.id)
        .outerjoin(Complex, Complex.kapt_code == User.last_active_complex)
        .group_by(User.id, Complex.name)
        .order_by(User.created_at.desc())
    )
    if q:
        stmt = stmt.where(User.email.ilike(f"%{q}%"))
    if role:
        stmt = stmt.where(User.role == role)
    stmt = stmt.offset((page - 1) * size).limit(size)

    rows = (await db.execute(stmt)).all()
    return {
        "items": [
            {
                "id": u.id,
                "email": u.email,
                "name": u.name,
                "role": u.role,
                "createdAt": u.created_at,
                "favoriteCount": favorite_count,
                "activeComplexName": active_complex_name,
            }
            for u, favorite_count, active_complex_name in rows
        ]
    }


@router.get("/guests/summary")
async def get_guests_summary(db: AsyncSession = Depends(get_db)) -> dict:
    """게스트는 계정이 없어 IP 해시로만 식별된다 - 개인별이 아니라 집계로만 보여준다.
    IP 해시 원본은 레이트리밋용으로 30일만 남기므로(app/auth/rate_limit.py의 _GC_AFTER)
    추이도 그 이상은 볼 수 없다."""
    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    calls_today = (
        await db.execute(
            select(func.count()).select_from(GuestAnalysisCall).where(GuestAnalysisCall.created_at >= today_start)
        )
    ).scalar_one()

    day_col = cast(GuestAnalysisCall.created_at, Date)
    trend_rows = (
        await db.execute(
            select(day_col, func.count())
            .where(GuestAnalysisCall.created_at >= now - timedelta(days=30))
            .group_by(day_col)
            .order_by(day_col)
        )
    ).all()

    top_rows = (
        await db.execute(
            select(GuestAnalysisCall.ip_hash, func.count())
            .group_by(GuestAnalysisCall.ip_hash)
            .order_by(func.count().desc())
            .limit(10)
        )
    ).all()

    return {
        "callsToday": calls_today,
        "dailyTrend": [{"date": d.isoformat(), "count": c} for d, c in trend_rows],
        # 해시 전체(64자)는 의미가 없어 앞 10자만 - "같은 출처가 반복되는지" 구분용이지, 신원 확인용이 아니다.
        "topIpHashes": [{"ipHashPrefix": h[:10], "count": c} for h, c in top_rows],
    }


# ---------- TEMP: DB 왕복 지연 진단용 (확인 후 제거 예정) ----------
@router.get("/debug/db-latency")
async def debug_db_latency(db: AsyncSession = Depends(get_db)) -> dict:
    samples = []
    for _ in range(10):
        start = time.perf_counter()
        await db.execute(text("SELECT 1"))
        samples.append(round((time.perf_counter() - start) * 1000, 2))
    return {"samplesMs": samples}


# ---------- 관리자 프로필 ----------
@router.get("/profile")
async def get_profile(user: User = Depends(require_admin)) -> dict:
    return {"id": user.id, "name": user.name, "email": user.email, "role": user.role, "createdAt": user.created_at}
