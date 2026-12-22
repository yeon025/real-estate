import hashlib
import hmac
import random
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user_optional
from app.config import settings
from app.db.models import GuestAnalysisCall, User
from app.db.session import get_db

# 매 호출마다 지우면 낭비니, 낮은 확률로만 오래된 행을 치운다(별도 배치/스케줄러 없이).
# 차단 판단엔 하루치면 충분하지만, 관리자 대시보드의 게스트 추이 그래프가 볼 수 있는 기간이기도 해서
# 넉넉하게 30일을 남긴다.
_GC_PROBABILITY = 0.01
_GC_AFTER = timedelta(days=30)


def get_client_ip(request: Request) -> str:
    """Cloud Run은 X-Forwarded-For의 첫 값이 실제 클라이언트 IP다."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _hash_ip(ip: str) -> str:
    # 원본 IP를 DB에 남기지 않기 위해 해시만 저장한다. 새 시크릿을 따로 두지 않고 JWT_SECRET을 재사용.
    return hmac.new(settings.JWT_SECRET.encode(), ip.encode(), hashlib.sha256).hexdigest()


async def guest_analysis_rate_limit(
    request: Request,
    user: User | None = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db),
) -> None:
    """로그인 사용자는 그냥 통과시킨다. 게스트(토큰 없음/무효 토큰)는 IP 해시 기준으로
    짧은 창(버스트)과 하루 총량을 둘 다 넘지 않아야 호출이 허용된다."""
    if user is not None:
        return

    ip_hash = _hash_ip(get_client_ip(request))
    now = datetime.now(timezone.utc)

    if random.random() < _GC_PROBABILITY:
        await db.execute(delete(GuestAnalysisCall).where(GuestAnalysisCall.created_at < now - _GC_AFTER))

    async def _count_since(since: datetime) -> int:
        stmt = select(func.count()).select_from(GuestAnalysisCall).where(
            GuestAnalysisCall.ip_hash == ip_hash, GuestAnalysisCall.created_at >= since
        )
        return (await db.execute(stmt)).scalar_one()

    short_since = now - timedelta(minutes=settings.GUEST_ANALYSIS_LIMIT_SHORT_WINDOW_MIN)
    if await _count_since(short_since) >= settings.GUEST_ANALYSIS_LIMIT_SHORT:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "GUEST_RATE_LIMITED",
                "message": (
                    f"게스트는 {settings.GUEST_ANALYSIS_LIMIT_SHORT_WINDOW_MIN}분에 "
                    f"{settings.GUEST_ANALYSIS_LIMIT_SHORT}회까지 분석할 수 있어요. 잠시 후 다시 시도하거나 로그인해주세요."
                ),
            },
        )

    day_since = now - timedelta(days=1)
    if await _count_since(day_since) >= settings.GUEST_ANALYSIS_LIMIT_DAILY:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "GUEST_RATE_LIMITED",
                "message": f"게스트는 하루 {settings.GUEST_ANALYSIS_LIMIT_DAILY}회까지 분석할 수 있어요. 더 쓰려면 로그인해주세요.",
            },
        )

    # 호출 "시도" 자체를 센다 - LLM이 타임아웃/에러로 끝나도 이미 비용이 나갔으므로 실패했다고 빼주지 않는다.
    db.add(GuestAnalysisCall(ip_hash=ip_hash))
    await db.commit()
