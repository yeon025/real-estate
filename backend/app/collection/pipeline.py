"""관리자 '데이터 수집' 화면의 2단계 플로우.
call(): 외부 API를 실제로 호출하고 파싱/검증만 한다 - DB 데이터 테이블은 절대 건드리지 않는다.
apply(): call()이 남긴 collection_jobs.parsed_items를 읽어 실제로 upsert한다 (재호출 없음).
"""

from __future__ import annotations

import asyncio
import json
import time
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import column, delete, func, select, text, tuple_, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.collection.matching import match_complex_id
from app.collection.parsing import (
    normalize_complex_info,
    normalize_complex_list_item,
    normalize_rent_item,
    normalize_sale_item,
    parse_molit_xml,
)
from app.db.models import Apartment, CollectionJob, Complex, RentTransaction, SaleTransaction
from app.services import (
    apartment_info_service,
    apartment_rent_service,
    apartment_sale_service,
    complex_service,
)

KINDS = ("sale", "rent", "complex_list", "complex_info", "rematch")
_REMATCH_TABLES = {"sale": SaleTransaction, "rent": RentTransaction}
MAX_PAGES = 50  # 한 번의 수집 요청이 과도하게 많은 페이지를 반복 호출하지 않도록 하는 안전장치
PAGE_RETRY_ATTEMPTS = 3  # 공공데이터 API가 일시적으로 (레이트리밋 등) 빈/오류 응답을 주는 경우를 대비한 재시도 횟수
PAGE_RETRY_DELAY_SEC = 0.5

# 용량 관리: Supabase 무료 플랜(500MB)에서 collection_jobs가 원본 응답/파싱 결과로 비대해지는 것을 막는다.
# - 미리보기(previewed) 후 이 기간 안에 저장하지 않으면 만료되어 parsed_items가 비워진다.
# - 원본 응답(raw_response)은 실패/일부 제외 job만, 앞부분 RAW_RESPONSE_KEEP_CHARS 자까지만 남긴다.
# - 종결된(success/failed/warning) job도 행 수 자체가 JOB_HISTORY_MAX_ROWS를 넘으면 오래된 것부터 지운다.
PREVIEW_TTL = timedelta(days=3)
RAW_RESPONSE_KEEP_CHARS = 5000
JOB_HISTORY_MAX_ROWS = 10000
PREVIEW_EXPIRED_TITLE = "미리보기 만료"
PREVIEW_EXPIRED_DETAIL = "미리보기 후 3일 안에 저장하지 않아 만료되었습니다. 다시 수집해 주세요."
_TERMINAL_JOB_STATES = ("success", "failed", "warning")


def _clip_raw(raw: str | None) -> str | None:
    if raw is not None and len(raw) > RAW_RESPONSE_KEEP_CHARS:
        return raw[:RAW_RESPONSE_KEEP_CHARS]
    return raw


def _mark_expired(job: CollectionJob) -> None:
    """저장되지 않은 미리보기를 만료 처리한다. state를 failed로 두어 기존 UI의 '같은 조건으로 재시도'를 그대로 쓴다."""
    job.state = "failed"
    job.parsed_items = None
    job.raw_response = _clip_raw(job.raw_response)
    job.error_title = f"{job.error_title} / {PREVIEW_EXPIRED_TITLE}"[:200] if job.error_title else PREVIEW_EXPIRED_TITLE
    job.error_detail = f"{job.error_detail}\n{PREVIEW_EXPIRED_DETAIL}"[:1000] if job.error_detail else PREVIEW_EXPIRED_DETAIL


async def expire_stale_previews(db: AsyncSession) -> int:
    """PREVIEW_TTL이 지난 previewed job을 만료 처리하고 건수를 돌려준다. 별도 스케줄러 없이 call() 시작 시 호출된다.
    raw_response/parsed_items를 앱 서버로 끌어오지 않도록 단일 UPDATE로 처리한다(egress 절감)."""
    cutoff = datetime.now(timezone.utc) - PREVIEW_TTL
    result = await db.execute(
        update(CollectionJob)
        .where(CollectionJob.state == "previewed", CollectionJob.requested_at < cutoff)
        .values(
            state="failed",
            parsed_items=None,
            raw_response=func.left(CollectionJob.raw_response, RAW_RESPONSE_KEEP_CHARS),
            error_title=func.left(
                func.coalesce(CollectionJob.error_title + f" / {PREVIEW_EXPIRED_TITLE}", PREVIEW_EXPIRED_TITLE), 200
            ),
            error_detail=func.left(
                func.coalesce(CollectionJob.error_detail + f"\n{PREVIEW_EXPIRED_DETAIL}", PREVIEW_EXPIRED_DETAIL), 1000
            ),
        )
    )
    await db.commit()
    return result.rowcount or 0


async def trim_job_history(db: AsyncSession) -> int:
    """collection_jobs 행 수가 JOB_HISTORY_MAX_ROWS를 넘으면, 종결 상태(success/failed/warning) job 중
    오래된 것부터 초과분만큼 지운다. previewed/applying은 저장 전 작업이라 건드리지 않는다.
    expire_stale_previews()와 같은 이유로 별도 스케줄러 없이 call() 시작 시 호출된다."""
    total = (await db.execute(select(func.count()).select_from(CollectionJob))).scalar_one()
    overflow = total - JOB_HISTORY_MAX_ROWS
    if overflow <= 0:
        return 0
    old_ids = (
        await db.execute(
            select(CollectionJob.id)
            .where(CollectionJob.state.in_(_TERMINAL_JOB_STATES))
            .order_by(CollectionJob.requested_at)
            .limit(overflow)
        )
    ).scalars().all()
    if old_ids:
        await db.execute(delete(CollectionJob).where(CollectionJob.id.in_(old_ids)))
        await db.commit()
    return len(old_ids)


async def _find_reusable_preview(db: AsyncSession, *, kind: str, params: dict) -> CollectionJob | None:
    """만료되지 않은 `previewed` job 중 request_params가 완전히 같은 것이 있으면 돌려준다.
    외부 API를 또 부르지 않고 그 job을 그대로 재사용해 재호출 횟수를 줄이기 위함. `rematch`는
    외부 API를 부르지 않고 DB의 최신 상태(apartments.complex_id)를 매번 다시 봐야 하므로 제외한다."""
    if kind == "rematch":
        return None
    cutoff = datetime.now(timezone.utc) - PREVIEW_TTL
    candidates = (
        await db.execute(
            select(CollectionJob.id, CollectionJob.request_params)
            .where(CollectionJob.kind == kind, CollectionJob.state == "previewed", CollectionJob.requested_at >= cutoff)
            .order_by(CollectionJob.requested_at.desc())
        )
    ).all()
    for job_id, request_params in candidates:
        if request_params == params:
            return await db.get(CollectionJob, job_id)
    return None


def _empty_result_detail(kind: str, params: dict) -> str:
    """정상 응답이지만 조회된 항목이 0건일 때, 무엇을 조회했는지 그대로 보여준다."""
    if kind == "complex_info":
        return f"kaptCode={params.get('kapt_code')}: 조회된 단지 정보가 없습니다. kaptCode가 올바른지 확인해 주세요."
    if kind in ("sale", "rent"):
        return f"lawd_cd={params.get('lawd_cd')}, deal_ymd={params.get('deal_ymd')}: 해당 지역/월에 실거래 데이터가 없습니다."
    if kind == "complex_list":
        return f"sigungu_code={params.get('sigungu_code')}: 해당 지역에 등록된 단지가 없습니다."
    if kind == "rematch":
        return f"sgg_cd={params.get('sgg_cd')}, target={params.get('target')}: 재매칭으로 새로 연결할 수 있는 거래가 없습니다."
    return "조회된 데이터가 없습니다."


async def _fetch_sale_rent_page(service_fn, lawd_cd: str, deal_ymd: str, page_no: int, num_of_rows: int):
    """다음 페이지를 재시도와 함께 가져온다. 실패하면 (None, None)을 반환한다."""
    for attempt in range(PAGE_RETRY_ATTEMPTS):
        next_result = await service_fn(lawd_cd, deal_ymd, page_no, num_of_rows)
        if next_result.get("ok") and next_result.get("raw"):
            try:
                next_batch = parse_molit_xml(next_result["raw"])
            except Exception:  # noqa: BLE001 - 파싱 실패는 재시도 대상
                next_batch = None
            if next_batch is not None and next_batch.result_code in ("000", "00"):
                return next_result, next_batch
        if attempt < PAGE_RETRY_ATTEMPTS - 1:
            await asyncio.sleep(PAGE_RETRY_DELAY_SEC)
    return None, None


async def _fetch_complex_list_page(sigungu_code: str, page_no: int, num_of_rows: int):
    """다음 페이지를 재시도와 함께 가져온다. 실패하면 (None, None)을 반환한다."""
    for attempt in range(PAGE_RETRY_ATTEMPTS):
        next_result = await complex_service.get_apartment_complexes(sigungu_code, page_no, num_of_rows)
        if next_result.get("ok"):
            next_items = (((next_result.get("json") or {}).get("response") or {}).get("body") or {}).get("items") or []
            if next_items:
                return next_result, next_items
        if attempt < PAGE_RETRY_ATTEMPTS - 1:
            await asyncio.sleep(PAGE_RETRY_DELAY_SEC)
    return None, None


async def _fetch_complex_info_retry(kapt_code: str) -> dict:
    """item이 없으면 재시도한다. 실제로 확인된 바로는, 존재하는 kaptCode에도 레이트리밋 등으로
    OpenAPI_ServiceResponse 오류 봉투(예: HTTP_ERROR)가 자주 섞여 오므로, 그 오류 봉투도
    "진짜 오류"로 단정하지 않고 동일하게 재시도 대상으로 둔다. 끝까지 실패하면 마지막 응답을 그대로 반환한다."""
    last = None
    for attempt in range(PAGE_RETRY_ATTEMPTS):
        last = await apartment_info_service.get_apartment_info(kapt_code)
        json_body = last.get("json") or {}
        if (json_body.get("response") or {}).get("body", {}).get("item"):
            return last
        if attempt < PAGE_RETRY_ATTEMPTS - 1:
            await asyncio.sleep(PAGE_RETRY_DELAY_SEC)
    return last


async def _rematch_call(db: AsyncSession, *, params: dict, method: str) -> CollectionJob:
    """외부 API를 전혀 부르지 않고, 이미 저장된 거래 중 complex_id가 비어 있는 것만 다시
    매칭해 본다. 같은 (아파트명, 법정동, 지번) 조합은 한 번만 match_complex_id를 돌려 중복
    계산을 피한다 - 노원구 기준 35,206개 미매칭 행이 153개 조합으로 줄어드는 식.
    실제 UPDATE는 apply()에서 한다; 여기서는 무엇이 몇 건이나 새로 연결될지만 계산한다."""
    sgg_cd = params.get("sgg_cd")
    target = params.get("target")
    table = _REMATCH_TABLES.get(target)
    if not sgg_cd or table is None:
        raise PipelineError("sgg_cd와 target(sale|rent)이 필요합니다.")

    requested_at = datetime.now(timezone.utc)
    started = time.monotonic()

    # 단지 연결(complex_id)은 거래가 아니라 건물(apartments)이 가진다. 아직 연결 안 된 건물을 찾고,
    # 그 건물에 딸린 대상 테이블의 거래 수를 센다 (미리보기 건수 = 새로 연결될 거래 행 수).
    combos = (
        await db.execute(
            select(Apartment.apt_nm, Apartment.umd_nm, Apartment.jibun, Apartment.build_year, func.count())
            .select_from(table)
            .join(Apartment, Apartment.id == table.apartment_id)
            .where(Apartment.sgg_cd == sgg_cd, Apartment.complex_id.is_(None))
            .group_by(Apartment.apt_nm, Apartment.umd_nm, Apartment.jibun, Apartment.build_year)
        )
    ).all()

    parsed_items: list[dict] = []
    complex_rows_cache: dict = {}
    for apt_nm, umd_nm, jibun, build_year, row_count in combos:
        kapt_code = await match_complex_id(
            db,
            sgg_cd=sgg_cd,
            apt_nm=apt_nm,
            umd_nm=umd_nm or None,
            jibun=jibun or None,
            build_year=build_year,
            rows_cache=complex_rows_cache,
        )
        if kapt_code is None:
            continue
        parsed_items.append(
            {
                "apt_nm": apt_nm,
                "umd_nm": umd_nm or None,
                "jibun": jibun or None,
                "kapt_code": kapt_code,
                "row_count": row_count,
            }
        )

    job = CollectionJob(
        kind="rematch",
        method=method,
        state="previewed" if parsed_items else "failed",
        request_params=params,
        # 조합이 아니라 실제로 새로 연결될 "행" 수를 보여줘야 미리보기 건수가 사용자에게 의미가
        # 있다 (조합 수는 153개여도 실제 영향받는 거래는 수만 건일 수 있음).
        requested_count=sum(item["row_count"] for item in parsed_items),
        failed_count=0,
        parsed_items=parsed_items,
        requested_at=requested_at,
        responded_at=datetime.now(timezone.utc),
        duration_ms=int((time.monotonic() - started) * 1000),
    )
    if not parsed_items:
        job.error_title = "반영할 데이터 없음"
        job.error_detail = _empty_result_detail("rematch", params)

    db.add(job)
    await db.commit()
    await db.refresh(job)
    return job


class PipelineError(Exception):
    pass


async def _sale_rent_precondition_warning(db: AsyncSession, lawd_cd: str | None) -> str | None:
    """매매/전월세는 complex_id 매칭에 단지 목록(complexes)이 필요하다. 아직 그 지역의
    단지 목록이 없으면, 수집 자체는 막지 않되(데이터는 정상적으로 받아온다) 나중에
    complex_id가 전부 비어 있을 수 있음을 미리 경고한다."""
    if not lawd_cd:
        return None
    count = (await db.execute(select(func.count()).select_from(Complex).where(Complex.sigungu_code == lawd_cd))).scalar_one()
    if count == 0:
        return "등록된 단지가 없습니다. 먼저 단지 목록을 수집하세요."
    return None


async def call(db: AsyncSession, *, kind: str, params: dict, method: str = "수동") -> CollectionJob:
    await expire_stale_previews(db)
    await trim_job_history(db)
    reusable = await _find_reusable_preview(db, kind=kind, params=params)
    if reusable is not None:
        reusable.reused = True  # DB 컬럼이 아니라, 이번 응답에서 "재사용됨"을 알려주기 위한 표시
        return reusable
    job = await _call(db, kind=kind, params=params, method=method)
    # 실패한 job의 원본 응답은 디버깅용으로 앞부분만 보관한다 (previewed는 저장 시점에 정리된다).
    if job.state == "failed" and job.raw_response and len(job.raw_response) > RAW_RESPONSE_KEEP_CHARS:
        job.raw_response = _clip_raw(job.raw_response)
        await db.commit()
        await db.refresh(job)
    job.reused = False
    return job


async def _call(db: AsyncSession, *, kind: str, params: dict, method: str = "수동") -> CollectionJob:
    if kind not in KINDS:
        raise PipelineError(f"알 수 없는 kind: {kind}")

    if kind == "rematch":
        return await _rematch_call(db, params=params, method=method)

    precondition_warning: str | None = None
    if kind in ("sale", "rent"):
        precondition_warning = await _sale_rent_precondition_warning(db, params.get("lawd_cd"))

    requested_at = datetime.now(timezone.utc)
    started = time.monotonic()

    if kind == "sale":
        result = await apartment_sale_service.get_apartment_sales(
            params["lawd_cd"], params["deal_ymd"], params.get("page_no", 1), params.get("num_of_rows", 100)
        )
    elif kind == "rent":
        result = await apartment_rent_service.get_apartment_rents(
            params["lawd_cd"], params["deal_ymd"], params.get("page_no", 1), params.get("num_of_rows", 100)
        )
    elif kind == "complex_list":
        result = await complex_service.get_apartment_complexes(
            params["sigungu_code"], params.get("page_no", 1), params.get("num_of_rows", 100)
        )
    else:  # complex_info
        result = await _fetch_complex_info_retry(params["kapt_code"])

    duration_ms = int((time.monotonic() - started) * 1000)
    responded_at = datetime.now(timezone.utc)

    job = CollectionJob(
        kind=kind,
        method=method,
        state="failed",
        request_params=params,
        http_status=result.get("status_code"),
        raw_response=result.get("raw"),
        requested_at=requested_at,
        responded_at=responded_at,
        duration_ms=duration_ms,
    )

    if not result.get("ok"):
        job.error_title = "외부 API 호출 실패"
        job.error_detail = result.get("detail") or f"HTTP {result.get('status_code')}"
        db.add(job)
        await db.commit()
        await db.refresh(job)
        return job

    parsed_items: list[dict] = []
    fail_reasons: list[str] = []
    pagination_incomplete = False

    if kind in ("sale", "rent"):
        if not result.get("raw"):
            job.error_title = "빈 응답"
            job.error_detail = "원본 응답 본문이 비어 있습니다."
            db.add(job)
            await db.commit()
            await db.refresh(job)
            return job
        try:
            batch = parse_molit_xml(result["raw"])
        except Exception as exc:  # noqa: BLE001 - XML 파싱 실패는 전부 job 실패로 기록
            job.error_title = "XML 파싱 실패"
            job.error_detail = str(exc)
            db.add(job)
            await db.commit()
            await db.refresh(job)
            return job

        if batch.result_code not in ("000", "00"):
            job.error_title = "공식 API 오류 응답"
            job.error_detail = f"resultCode={batch.result_code} resultMsg={batch.result_msg}"
            job.requested_count = batch.total_count
            db.add(job)
            await db.commit()
            await db.refresh(job)
            return job

        normalize_fn = normalize_sale_item if kind == "sale" else normalize_rent_item
        num_of_rows = params.get("num_of_rows", 100)
        page_no = params.get("page_no", 1)
        service_fn = apartment_sale_service.get_apartment_sales if kind == "sale" else apartment_rent_service.get_apartment_rents

        # 1페이지 자체가 레이트리밋 등 일시적인 사유로 빈 응답을 주는 경우가 있다 (단지목록에서
        # 실제로 관찰된 것과 동일한 패턴). 비어 있으면 "해당 월에 거래가 없다"로 단정하지 않고
        # 같은 페이지를 재시도해 확인한다.
        if not batch.items:
            retry_result, retry_batch = await _fetch_sale_rent_page(service_fn, params["lawd_cd"], params["deal_ymd"], page_no, num_of_rows)
            if retry_batch is not None and retry_batch.items:
                result = retry_result
                job.http_status = result.get("status_code")
                job.raw_response = result.get("raw")
                batch = retry_batch

        for raw_item in batch.items:
            normalized, reason = normalize_fn(raw_item)
            if normalized is None:
                fail_reasons.append(reason or "알 수 없는 오류")
            else:
                parsed_items.append(normalized)
        job.requested_count = batch.total_count if batch.total_count is not None else len(batch.items)

        # 1페이지에 요청 건수(num_of_rows)보다 많은 데이터가 있으면, 전체 건수를 다 받을 때까지
        # 다음 페이지를 이어서 호출한다. (총 건수는 매 페이지 응답에 동일하게 들어있다.)
        raw_pages = [result["raw"]]
        items_received = len(batch.items)

        while (
            len(batch.items) == num_of_rows
            and batch.total_count is not None
            and items_received < batch.total_count
            and len(raw_pages) < MAX_PAGES
        ):
            page_no += 1
            next_result, next_batch = await _fetch_sale_rent_page(service_fn, params["lawd_cd"], params["deal_ymd"], page_no, num_of_rows)
            if next_batch is None:
                pagination_incomplete = True
                break

            raw_pages.append(next_result["raw"])
            for raw_item in next_batch.items:
                normalized, reason = normalize_fn(raw_item)
                if normalized is None:
                    fail_reasons.append(reason or "알 수 없는 오류")
                else:
                    parsed_items.append(normalized)
            items_received += len(next_batch.items)
            batch = next_batch

        if len(raw_pages) > 1:
            job.raw_response = json.dumps(raw_pages)
            job.duration_ms = int((time.monotonic() - started) * 1000)
            job.responded_at = datetime.now(timezone.utc)

    elif kind == "complex_list":
        items = (((result.get("json") or {}).get("response") or {}).get("body") or {}).get("items") or []
        num_of_rows = params.get("num_of_rows", 100)
        page_no = params.get("page_no", 1)

        # 1페이지 자체가 레이트리밋 등 일시적인 사유로 빈 응답을 주는 경우가 실제로 관찰됨
        # (같은 지역을 반복 호출해 보면 간헐적으로 items가 비어 있다가 다시 정상 응답함).
        # 빈 응답을 그대로 "해당 지역에 단지가 없다"로 단정하지 않도록, 같은 페이지를 재시도해 확인한다.
        if not items:
            retry_result, retry_items = await _fetch_complex_list_page(params["sigungu_code"], page_no, num_of_rows)
            if retry_items:
                result = retry_result
                job.http_status = result.get("status_code")
                job.raw_response = result.get("raw")
                items = retry_items

        # 재시도 후에도 비어 있으면 "해당 지역에 단지가 없다"로 단정하기 전에, complex_info와
        # 동일하게 OpenAPI_ServiceResponse 오류 봉투(예: HTTP_ERROR)가 온 건 아닌지 먼저 확인한다.
        if not items:
            service_err = ((result.get("json") or {}).get("OpenAPI_ServiceResponse") or {}).get("cmmMsgHeader")
            if service_err:
                job.error_title = "공식 API 오류 응답"
                job.error_detail = (
                    f"sigunguCode={params['sigungu_code']}: {service_err.get('returnAuthMsg') or service_err.get('errMsg')} "
                    f"(returnReasonCode={service_err.get('returnReasonCode')})"
                )
                db.add(job)
                await db.commit()
                await db.refresh(job)
                return job

        total_count = (((result.get("json") or {}).get("response") or {}).get("body") or {}).get("totalCount", len(items))
        job.requested_count = total_count
        for raw_item in items:
            normalized, reason = normalize_complex_list_item(raw_item)
            if normalized is None:
                fail_reasons.append(reason or "알 수 없는 오류")
            else:
                parsed_items.append(normalized)

        # sale/rent와 동일하게, 1페이지에 요청 건수보다 많은 단지가 있으면 전체를 받을 때까지 이어서 호출한다.
        raw_pages = [result["raw"]]
        items_received = len(items)

        while (
            len(items) == num_of_rows
            and isinstance(total_count, int)
            and items_received < total_count
            and len(raw_pages) < MAX_PAGES
        ):
            page_no += 1
            next_result, next_items = await _fetch_complex_list_page(params["sigungu_code"], page_no, num_of_rows)
            if next_items is None:
                pagination_incomplete = True
                break

            raw_pages.append(next_result["raw"])
            for raw_item in next_items:
                normalized, reason = normalize_complex_list_item(raw_item)
                if normalized is None:
                    fail_reasons.append(reason or "알 수 없는 오류")
                else:
                    parsed_items.append(normalized)
            items_received += len(next_items)
            items = next_items

        if len(raw_pages) > 1:
            job.raw_response = json.dumps(raw_pages)
            job.duration_ms = int((time.monotonic() - started) * 1000)
            job.responded_at = datetime.now(timezone.utc)

    else:  # complex_info
        json_body = result.get("json") or {}
        # kaptCode 형식이 잘못되었거나 서비스 자체 오류일 때는 body.item이 아니라
        # 이 별도 오류 봉투(OpenAPI_ServiceResponse)로 온다 - 실제 호출로 확인됨.
        service_err = (json_body.get("OpenAPI_ServiceResponse") or {}).get("cmmMsgHeader")
        if service_err:
            job.error_title = "공식 API 오류 응답"
            job.error_detail = (
                f"kaptCode={params.get('kapt_code')}: {service_err.get('returnAuthMsg') or service_err.get('errMsg')} "
                f"(returnReasonCode={service_err.get('returnReasonCode')})"
            )
            db.add(job)
            await db.commit()
            await db.refresh(job)
            return job

        item = (json_body.get("response") or {}).get("body", {}).get("item")
        job.requested_count = 1 if item else 0
        if not item:
            fail_reasons.append(f"kaptCode={params.get('kapt_code')}: 조회 결과가 없습니다 (단지가 존재하지 않거나 서비스에 등록되지 않음)")
        else:
            normalized, reason = normalize_complex_info(item)
            if normalized is None:
                fail_reasons.append(reason or "알 수 없는 오류")
            else:
                parsed_items.append(normalized)

    job.parsed_items = parsed_items
    job.failed_count = len(fail_reasons)
    if fail_reasons:
        job.error_title = f"{len(fail_reasons)}건이 반영 대상에서 제외됨"
        shown = fail_reasons[:10]
        job.error_detail = "\n".join(f"- {reason}" for reason in shown)
        if len(fail_reasons) > len(shown):
            job.error_detail += f"\n- ...외 {len(fail_reasons) - len(shown)}건 (사유는 위와 동일한 패턴)"

    if pagination_incomplete:
        incomplete_note = (
            f"외부 API가 일시적으로 응답하지 않아 전체 {job.requested_count}건 중 {len(parsed_items)}건만 가져왔습니다. "
            "다시 수집을 시도해 주세요."
        )
        if job.error_title:
            job.error_title = f"{job.error_title} / 일부 페이지 수집 실패"
            job.error_detail = f"{job.error_detail}\n{incomplete_note}"
        else:
            job.error_title = "일부 페이지 수집 실패"
            job.error_detail = incomplete_note

    if precondition_warning:
        if job.error_title:
            job.error_title = f"{job.error_title} / 단지 목록 필요"
            job.error_detail = f"{job.error_detail}\n{precondition_warning}"
        else:
            job.error_title = "단지 목록 필요"
            job.error_detail = precondition_warning

    job.state = "previewed" if parsed_items else "failed"
    if not parsed_items and not job.error_title:
        job.error_title = "반영할 데이터 없음"
        job.error_detail = _empty_result_detail(kind, params)

    db.add(job)
    await db.commit()
    await db.refresh(job)
    return job


# 거래 행이 아니라 apartments(건물)에 저장되는 필드. 거래 테이블에는 apartment_id만 남는다.
_APARTMENT_FIELDS = ("apt_nm", "umd_nm", "jibun", "build_year", "apt_seq")


def _apartment_cache_key(item: dict) -> tuple:
    apt_seq = item.get("apt_seq") or ""
    if apt_seq:
        return (apt_seq,)
    return ("", item["sgg_cd"], item.get("umd_nm") or "", item.get("jibun") or "", item["apt_nm"])


async def _prefetch_apartments(db: AsyncSession, items: list[dict]) -> dict:
    """이 작업에 등장하는, 이미 DB에 있는 건물들을 한 번에 조회해둔다. apt_seq가 있는 건물과
    없는 건물을 각각 한 번의 IN 쿼리로 묶어서 가져온다."""
    prefetch: dict = {}
    apt_seqs = {item.get("apt_seq") for item in items if item.get("apt_seq")}
    addr_keys = [
        (item["sgg_cd"], item.get("umd_nm") or "", item.get("jibun") or "", item["apt_nm"])
        for item in items
        if not item.get("apt_seq")
    ]
    if apt_seqs:
        rows = (await db.execute(select(Apartment).where(Apartment.apt_seq.in_(apt_seqs)))).scalars().all()
        for row in rows:
            prefetch[(row.apt_seq,)] = row
    if addr_keys:
        rows = (
            await db.execute(
                select(Apartment).where(
                    Apartment.apt_seq == "",
                    tuple_(Apartment.sgg_cd, Apartment.umd_nm, Apartment.jibun, Apartment.apt_nm).in_(addr_keys),
                )
            )
        ).scalars().all()
        for row in rows:
            prefetch[("", row.sgg_cd, row.umd_nm, row.jibun, row.apt_nm)] = row
    return prefetch


async def _bulk_insert_new_apartments(db: AsyncSession, to_create: list[tuple]) -> dict:
    """prefetch에 없던(신규) 건물들을 apt_seq 유무로 나눠 각각 한 번의 INSERT로 묶어 넣는다.
    건물 하나당 INSERT+flush를 따로 하면 왕복이 건물 수만큼 쌓이므로(실측: Cloud Run↔DB 왕복
    1회 ~66ms, 133건에 11초), 신규 건물도 거래처럼 배치로 넣는다."""
    created: dict = {}
    seq_values = [
        {
            "apt_seq": key[0],
            "sgg_cd": item["sgg_cd"],
            "umd_nm": item.get("umd_nm") or "",
            "jibun": item.get("jibun") or "",
            "apt_nm": item["apt_nm"],
            "build_year": item.get("build_year"),
            "complex_id": complex_id,
        }
        for key, item, complex_id in to_create
        if key[0]
    ]
    addr_values = [
        {
            "apt_seq": "",
            "sgg_cd": item["sgg_cd"],
            "umd_nm": item.get("umd_nm") or "",
            "jibun": item.get("jibun") or "",
            "apt_nm": item["apt_nm"],
            "build_year": item.get("build_year"),
            "complex_id": complex_id,
        }
        for key, item, complex_id in to_create
        if not key[0]
    ]
    if seq_values:
        result = await db.execute(
            pg_insert(Apartment)
            .values(seq_values)
            .on_conflict_do_nothing(index_elements=[Apartment.apt_seq], index_where=text("apt_seq <> ''"))
            .returning(Apartment.id, Apartment.apt_seq)
        )
        for aid, apt_seq in result.all():
            created[(apt_seq,)] = aid
    if addr_values:
        result = await db.execute(
            pg_insert(Apartment)
            .values(addr_values)
            .on_conflict_do_nothing(
                index_elements=[Apartment.sgg_cd, Apartment.umd_nm, Apartment.jibun, Apartment.apt_nm],
                index_where=text("apt_seq = ''"),
            )
            .returning(Apartment.id, Apartment.sgg_cd, Apartment.umd_nm, Apartment.jibun, Apartment.apt_nm)
        )
        for aid, sgg_cd, umd_nm, jibun, apt_nm in result.all():
            created[("", sgg_cd, umd_nm, jibun, apt_nm)] = aid
    return created


async def _resolve_apartments(db: AsyncSession, items: list[dict], complex_rows_cache: dict) -> dict:
    """items 전체가 속한 건물(apartments)의 id를 한 번에 구해 cache_key -> id dict로 돌려준다.
    전월세는 apt_seq(공식 건물 고유코드)가 있으면 그걸로, 없으면 (시군구, 법정동, 지번, 건물명)으로 식별한다
    (매매는 apt_seq가 없어 항상 후자). 건물 하나당 조회/생성을 따로 하면 왕복이 건물 수만큼 쌓이므로,
    존재 확인(prefetch)과 신규 생성을 각각 배치 쿼리 한 번으로 처리한다."""
    unique_items: dict[tuple, dict] = {}
    for item in items:
        unique_items.setdefault(_apartment_cache_key(item), item)

    prefetch = await _prefetch_apartments(db, items)

    cache: dict = {}
    to_create: list[tuple] = []
    for key, item in unique_items.items():
        complex_id = await match_complex_id(
            db,
            sgg_cd=item["sgg_cd"],
            apt_nm=item["apt_nm"],
            umd_nm=item.get("umd_nm"),
            jibun=item.get("jibun"),
            build_year=item.get("build_year"),
            rows_cache=complex_rows_cache,
        )
        apartment = prefetch.get(key)
        if apartment is None:
            to_create.append((key, item, complex_id))
        else:
            # 새로 연결할 수 있게 된 경우에만 갱신한다 - 이미 연결된 건물을 이름 표기가 달라졌다는 이유로 끊지 않는다.
            if complex_id is not None and apartment.complex_id != complex_id:
                apartment.complex_id = complex_id
            if apartment.build_year is None and item.get("build_year") is not None:
                apartment.build_year = item["build_year"]
            cache[key] = apartment.id

    if to_create:
        cache.update(await _bulk_insert_new_apartments(db, to_create))
        # 동시에 다른 작업이 같은 건물을 먼저 만들었을 때만 해당 - on_conflict_do_nothing이라 RETURNING에 안 걸림.
        missing = [(key, item) for key, item, _ in to_create if key not in cache]
        if missing:
            cache.update(await _prefetch_apartments(db, [item for _key, item in missing]))

    return cache


async def apply(db: AsyncSession, *, job_id: int) -> CollectionJob:
    job = await db.get(CollectionJob, job_id)
    if job is None:
        raise PipelineError("job을 찾을 수 없습니다.")
    if job.state != "previewed":
        raise PipelineError(f"previewed 상태의 job만 반영할 수 있습니다 (현재: {job.state}).")
    if job.requested_at < datetime.now(timezone.utc) - PREVIEW_TTL:
        _mark_expired(job)
        await db.commit()
        raise PipelineError(f"{PREVIEW_EXPIRED_TITLE}: {PREVIEW_EXPIRED_DETAIL}")

    items = job.parsed_items or []
    inserted = 0
    updated = 0

    if job.kind in ("sale", "rent"):
        model = SaleTransaction if job.kind == "sale" else RentTransaction
        constraint = "sale_transactions_pkey" if job.kind == "sale" else "rent_transactions_pkey"
        complex_rows_cache: dict = {}
        apartment_cache = await _resolve_apartments(db, items, complex_rows_cache)
        rows = []
        for item in items:
            row = {k: v for k, v in item.items() if k not in _APARTMENT_FIELDS}
            row.update(apartment_id=apartment_cache[_apartment_cache_key(item)])
            rows.append(row)

        # 행 하나당 INSERT를 한 번씩 실행하면 네트워크 왕복이 건수만큼 쌓여 느려지므로,
        # 여러 건을 하나의 INSERT 문으로 묶어서 왕복 횟수를 줄인다.
        # 이미 있는 거래는 건드리지 않는다(행을 다시 쓰면 디스크만 낭비된다). INSERT가 일어나 행이 돌아오면 신규,
        # 충돌로 건너뛰어 아무것도 안 돌아오면 이미 저장된 거래다. surrogate id가 없으니 PK 컬럼 아무거나 리턴받아 확인한다.
        CHUNK_SIZE = 500
        for i in range(0, len(rows), CHUNK_SIZE):
            chunk = rows[i : i + CHUNK_SIZE]
            result = await db.execute(
                pg_insert(model).values(chunk).on_conflict_do_nothing(constraint=constraint).returning(model.apartment_id)
            )
            chunk_inserted = len(result.all())
            inserted += chunk_inserted
            updated += len(chunk) - chunk_inserted

    elif job.kind == "rematch":
        sgg_cd = job.request_params["sgg_cd"]
        for item in items:
            # call() 시점과 동일한 조건(complex_id IS NULL)을 WHERE에도 다시 걸어, 그사이 다른
            # 작업이 먼저 채워 넣은 건물을 덮어쓰지 않는다 - 이미 매칭된 건물은 절대 건드리지 않는다.
            result = await db.execute(
                update(Apartment)
                .where(
                    Apartment.sgg_cd == sgg_cd,
                    Apartment.complex_id.is_(None),
                    Apartment.apt_nm == item["apt_nm"],
                    Apartment.umd_nm == (item["umd_nm"] or ""),
                    Apartment.jibun == (item["jibun"] or ""),
                )
                .values(complex_id=item["kapt_code"])
            )
            if result.rowcount:
                updated += item.get("row_count", 0)  # 새로 연결된 '거래 행' 수 (미리보기 건수와 같은 기준)

    elif job.kind == "complex_list":
        # 단지 하나당 INSERT를 따로 실행하면 왕복이 단지 수만큼 쌓이므로(실측: Cloud Run↔DB 왕복
        # 1회 ~66ms, 133건에 11초), 거래 INSERT와 동일하게 여러 건을 한 INSERT로 묶는다.
        # 같은 단지가 페이지 중복 등으로 두 번 오면 한 INSERT 안에서 같은 충돌 키를 두 번 건드리게 돼
        # "ON CONFLICT DO UPDATE command cannot affect row a second time" 에러가 나므로, 먼저
        # kapt_code로 중복을 접는다(나중 것이 이김 - 건별로 순서대로 덮어쓰던 기존 동작과 동일).
        deduped_rows = list({item["kapt_code"]: item for item in items}.values())
        CHUNK_SIZE = 500
        collected_at = datetime.now(timezone.utc)
        for i in range(0, len(deduped_rows), CHUNK_SIZE):
            chunk = deduped_rows[i : i + CHUNK_SIZE]
            stmt = pg_insert(Complex).values([{**item, "collected_at": collected_at} for item in chunk])
            result = await db.execute(
                stmt.on_conflict_do_update(
                    index_elements=[Complex.kapt_code],
                    set_={
                        "name": stmt.excluded.name,
                        "bjd_code": stmt.excluded.bjd_code,
                        "sigungu_code": stmt.excluded.sigungu_code,
                    },
                ).returning(Complex.kapt_code, (column("xmax") == 0))
            )
            for _pk, was_insert in result.all():
                if was_insert:
                    inserted += 1
                else:
                    updated += 1

    else:  # complex_info
        for item in items:
            existing = await db.get(Complex, item["kapt_code"])
            built_date = date.fromisoformat(item["built_date"]) if item.get("built_date") else None
            if existing is None:
                new_row = Complex(
                    kapt_code=item["kapt_code"],
                    name=item.get("name") or item["kapt_code"],
                    address=item.get("address"),
                    road_address=item.get("road_address"),
                    households=item.get("households"),
                    built_date=built_date,
                    sale_type=item.get("sale_type"),
                    bjd_code=item.get("bjd_code"),
                    sigungu_code=item.get("sigungu_code"),
                    raw_basic=item,
                    collected_at=datetime.now(timezone.utc),
                )
                db.add(new_row)
                inserted += 1
            else:
                existing.name = item.get("name") or existing.name
                existing.address = item.get("address") or existing.address
                existing.road_address = item.get("road_address") or existing.road_address
                existing.households = item.get("households") or existing.households
                existing.built_date = built_date or existing.built_date
                existing.sale_type = item.get("sale_type") or existing.sale_type
                existing.raw_basic = item
                existing.collected_at = datetime.now(timezone.utc)
                updated += 1

    job.added_count = inserted
    job.updated_count = updated
    job.state = "success" if not job.failed_count else "warning"
    # 저장이 끝났으므로 parsed_items는 더 필요 없다 (거래 테이블/단지 테이블에 이미 들어갔다).
    job.parsed_items = None
    # 원본 응답은 성공 시 버리고, 일부 제외(warning)일 때만 앞부분을 남긴다.
    job.raw_response = None if job.state == "success" else _clip_raw(job.raw_response)
    await db.commit()
    await db.refresh(job)
    return job


def job_region_expr():
    """작업이 대상으로 한 시군구 코드. kind마다 파라미터 이름이 달라 하나로 합친다
    (sale/rent=lawd_cd, complex_list=sigungu_code, rematch=sgg_cd)."""
    params = CollectionJob.request_params
    return func.coalesce(
        params["lawd_cd"].as_string(), params["sigungu_code"].as_string(), params["sgg_cd"].as_string()
    )


async def list_jobs(
    db: AsyncSession, *, kind: str | None, state: str | None, page: int, size: int, sgg: str | None = None
):
    stmt = select(CollectionJob).order_by(CollectionJob.requested_at.desc())
    if kind:
        stmt = stmt.where(CollectionJob.kind == kind)
    if state:
        stmt = stmt.where(CollectionJob.state == state)
    if sgg:
        stmt = stmt.where(job_region_expr() == sgg)
    stmt = stmt.offset((page - 1) * size).limit(size)
    result = await db.execute(stmt)
    return result.scalars().all()
