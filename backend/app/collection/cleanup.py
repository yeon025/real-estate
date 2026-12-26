"""관리자 "수집 현황" 화면에서, 한 구(시군구)의 단지 매칭이 충분히 끝났다고 **관리자가 직접 판단**하면
그 구에서 단지에 매칭되지 않은 매매/전월세 거래와, 그 거래만 참조하던 건물(apartments)을 지운다.

최소 안전장치: 그 구의 단지 목록(complex_list)을 한 번도 수집하지 않았으면 막는다 - 그런 구는
"매칭에 실패한 것"이 아니라 "매칭을 시도조차 못 한 것"이라 지우면 안 되는 데이터를 지우게 된다.
그 외의 "충분히 끝났는지" 판단은 전적으로 관리자의 몫이다(call()/apply()와 같은 철학 - 자동 기준을
추가로 강제하지 않는다).

삭제는 되돌릴 수 없다 - 복구하려면 해당 지역·월을 외부 API로 다시 호출해야 한다. collection_jobs에
남기는 기록도 call()/apply()와 동일하게 용량 관리를 위해 건수만 남기고 개별 항목 목록은 저장하지 않는다.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Apartment, CollectionJob, Complex, RentTransaction, SaleTransaction


class CleanupError(Exception):
    pass


async def _check_safety(db: AsyncSession, sgg_cd: str) -> None:
    complex_count = (
        await db.execute(select(func.count()).select_from(Complex).where(Complex.sigungu_code == sgg_cd))
    ).scalar_one()
    if complex_count == 0:
        raise CleanupError(
            f"sgg_cd={sgg_cd}: 이 구는 단지 목록(complex_list)을 한 번도 수집하지 않았습니다. "
            "매칭 실패가 아니라 매칭을 시도조차 못 한 상태일 수 있으니, 먼저 단지 목록을 수집한 뒤 다시 확인하세요."
        )


async def _unmatched_apartment_ids(db: AsyncSession, sgg_cd: str) -> list[int]:
    rows = (
        await db.execute(select(Apartment.id).where(Apartment.sgg_cd == sgg_cd, Apartment.complex_id.is_(None)))
    ).scalars().all()
    return list(rows)


async def preview(db: AsyncSession, *, sgg_cd: str) -> dict:
    """삭제 없이, 지울 대상이 몇 건인지만 센다."""
    await _check_safety(db, sgg_cd)
    apartment_ids = await _unmatched_apartment_ids(db, sgg_cd)
    if not apartment_ids:
        return {"apartmentCount": 0, "saleCount": 0, "rentCount": 0}

    sale_count = (
        await db.execute(
            select(func.count()).select_from(SaleTransaction).where(SaleTransaction.apartment_id.in_(apartment_ids))
        )
    ).scalar_one()
    rent_count = (
        await db.execute(
            select(func.count()).select_from(RentTransaction).where(RentTransaction.apartment_id.in_(apartment_ids))
        )
    ).scalar_one()
    return {"apartmentCount": len(apartment_ids), "saleCount": sale_count, "rentCount": rent_count}


async def confirm(db: AsyncSession, *, sgg_cd: str, method: str = "수동") -> CollectionJob:
    """preview()와 같은 조건으로 실제 삭제한다. 외래키 때문에 거래를 먼저 지우고, 그 뒤 거래가
    하나도 안 남은 건물(apartments)을 지운다 - 건물만 남으면 다음 수집 때 이미 있는 건물로 다시
    잡혀 용량 절감 효과가 없다."""
    await _check_safety(db, sgg_cd)
    requested_at = datetime.now(timezone.utc)
    started = time.monotonic()

    apartment_ids = await _unmatched_apartment_ids(db, sgg_cd)
    deleted_sale = 0
    deleted_rent = 0
    if apartment_ids:
        result = await db.execute(delete(SaleTransaction).where(SaleTransaction.apartment_id.in_(apartment_ids)))
        deleted_sale = result.rowcount or 0
        result = await db.execute(delete(RentTransaction).where(RentTransaction.apartment_id.in_(apartment_ids)))
        deleted_rent = result.rowcount or 0
        await db.execute(delete(Apartment).where(Apartment.id.in_(apartment_ids)))

    job = CollectionJob(
        kind="cleanup",
        method=method,
        state="success",
        request_params={"sgg_cd": sgg_cd},
        requested_count=len(apartment_ids),
        added_count=deleted_sale + deleted_rent,  # 삭제된 거래 수(매매+전월세 합) - 건수만 기록, 개별 항목은 안 남김
        updated_count=len(apartment_ids),  # 같이 삭제된 건물(apartments) 수
        failed_count=0,
        requested_at=requested_at,
        responded_at=datetime.now(timezone.utc),
        duration_ms=int((time.monotonic() - started) * 1000),
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)
    return job
