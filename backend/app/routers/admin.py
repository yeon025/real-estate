import time
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import Integer, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import require_admin
from app.collection import pipeline
from app.collection.pipeline import PipelineError
from app.db.models import (
    AdminNotificationSettings,
    CollectionJob,
    Complex,
    RentTransaction,
    SaleTransaction,
    User,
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
@router.get("/datasets")
async def get_datasets(db: AsyncSession = Depends(get_db)) -> dict:
    sale_count, sale_min, sale_max = (
        await db.execute(
            select(
                func.count(),
                func.min(func.concat(SaleTransaction.deal_year, "-", SaleTransaction.deal_month)),
                func.max(func.concat(SaleTransaction.deal_year, "-", SaleTransaction.deal_month)),
            )
        )
    ).one()
    rent_count, rent_min, rent_max = (
        await db.execute(
            select(
                func.count(),
                func.min(func.concat(RentTransaction.deal_year, "-", RentTransaction.deal_month)),
                func.max(func.concat(RentTransaction.deal_year, "-", RentTransaction.deal_month)),
            )
        )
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
        "sale": {"storedCount": sale_count, "rangeFrom": sale_min, "rangeTo": sale_max, "lastCollectedAt": sale_last},
        "rent": {"storedCount": rent_count, "rangeFrom": rent_min, "rangeTo": rent_max, "lastCollectedAt": rent_last},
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
                    func.sum((table.complex_id.is_(None)).cast(Integer)),
                )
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

    for code, count, last in (
        await db.execute(
            select(Complex.sigungu_code, func.count(), func.max(Complex.collected_at))
            .where(Complex.sigungu_code.like(f"{COVERAGE_SIDO_PREFIX}%"))
            .group_by(Complex.sigungu_code)
        )
    ).all():
        entry(code)["complex"] = {"storedCount": count, "lastCollectedAt": last}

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
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "JOB_NOT_FOUND", "message": "작업을 찾을 수 없습니다."})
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
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail={"code": "INVALID_KIND", "message": str(exc)}) from exc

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
    }


class CollectApplyBody(BaseModel):
    jobId: int


@router.post("/collect/apply")
async def collect_apply(body: CollectApplyBody, db: AsyncSession = Depends(get_db)) -> dict:
    try:
        job = await pipeline.apply(db, job_id=body.jobId)
    except PipelineError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail={"code": "APPLY_FAILED", "message": str(exc)}) from exc

    return {
        "jobId": job.id,
        "state": job.state,
        "addedCount": job.added_count,
        "updatedCount": job.updated_count,
        "failedCount": job.failed_count,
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
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail={"code": "INVALID_KIND", "message": f"알 수 없는 kind: {kind}"})

    latency_ms = int((time.monotonic() - started) * 1000)
    return {"kind": kind, "ok": bool(result.get("ok")), "httpStatus": result.get("status_code"), "latencyMs": latency_ms}


# ---------- 관리자 프로필 / 알림 설정 ----------
@router.get("/profile")
async def get_profile(user: User = Depends(require_admin)) -> dict:
    return {"id": user.id, "name": user.name, "email": user.email, "role": user.role, "createdAt": user.created_at}


@router.get("/notification-settings")
async def get_notification_settings(
    user: User = Depends(require_admin), db: AsyncSession = Depends(get_db)
) -> dict:
    settings_row = await db.get(AdminNotificationSettings, user.id)
    if settings_row is None:
        settings_row = AdminNotificationSettings(admin_user_id=user.id)
        db.add(settings_row)
        await db.commit()
        await db.refresh(settings_row)
    return {"failure": settings_row.failure, "complete": settings_row.complete, "weekly": settings_row.weekly}


class NotificationSettingsBody(BaseModel):
    failure: bool
    complete: bool
    weekly: bool


@router.patch("/notification-settings")
async def update_notification_settings(
    body: NotificationSettingsBody, user: User = Depends(require_admin), db: AsyncSession = Depends(get_db)
) -> dict:
    settings_row = await db.get(AdminNotificationSettings, user.id)
    if settings_row is None:
        settings_row = AdminNotificationSettings(admin_user_id=user.id)
        db.add(settings_row)
    settings_row.failure = body.failure
    settings_row.complete = body.complete
    settings_row.weekly = body.weekly
    await db.commit()
    return {"failure": settings_row.failure, "complete": settings_row.complete, "weekly": settings_row.weekly}
