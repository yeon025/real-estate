import secrets

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user
from app.auth.google import GoogleAuthError, build_authorization_url, exchange_code_for_profile
from app.auth.jwt import create_access_token
from app.config import settings
from app.db.models import User
from app.db.session import get_db

router = APIRouter(prefix="/api/auth", tags=["auth"])


async def _login_or_create_user(code: str, db: AsyncSession) -> tuple[str, User]:
    profile = await exchange_code_for_profile(code)

    result = await db.execute(select(User).where(User.google_sub == profile["sub"]))
    user = result.scalar_one_or_none()
    if user is None:
        role = "admin" if profile["email"].lower() in settings.admin_email_set else "user"
        user = User(google_sub=profile["sub"], email=profile["email"], name=profile.get("name"), role=role)
        db.add(user)
        await db.commit()
        await db.refresh(user)

    token = create_access_token(user_id=user.id, role=user.role)
    return token, user


@router.get("/google/login")
async def google_login() -> dict:
    """프론트가 이 URL로 리다이렉트시키면 된다."""
    if not settings.GOOGLE_CLIENT_ID:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "GOOGLE_OAUTH_NOT_CONFIGURED", "message": "GOOGLE_CLIENT_ID가 설정되지 않았습니다."},
        )
    state = secrets.token_urlsafe(16)
    return {"authorizationUrl": build_authorization_url(state), "state": state}


class GoogleCallbackBody(BaseModel):
    code: str


@router.post("/google/callback")
async def google_callback(body: GoogleCallbackBody, db: AsyncSession = Depends(get_db)) -> dict:
    try:
        token, user = await _login_or_create_user(body.code, db)
    except GoogleAuthError as exc:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, detail={"code": "GOOGLE_AUTH_FAILED", "message": str(exc)}
        ) from exc

    return {
        "accessToken": token,
        "user": {"id": user.id, "name": user.name, "email": user.email, "role": user.role},
    }


@router.get("/google/callback")
async def google_callback_redirect(code: str, db: AsyncSession = Depends(get_db)) -> RedirectResponse:
    """구글이 브라우저를 직접 리다이렉트시키는 경로 (GET). 위 POST는 코드 교환 로직 단위 테스트/수동 호출용으로 남겨둔다.
    여기서는 토큰 발급 후 프론트엔드로 다시 리다이렉트한다 - SPA가 토큰을 받아갈 수 있도록."""
    try:
        token, _user = await _login_or_create_user(code, db)
    except GoogleAuthError:
        return RedirectResponse(f"{settings.FRONTEND_URL}/#/login?error=google_auth_failed")

    return RedirectResponse(f"{settings.FRONTEND_URL}/#/auth/callback?token={token}")


@router.get("/me")
async def me(user: User = Depends(get_current_user)) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "lastActiveComplex": user.last_active_complex,
    }
