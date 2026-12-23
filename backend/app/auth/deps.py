import jwt as pyjwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app import errors
from app.auth.jwt import decode_access_token
from app.db.models import User
from app.db.session import get_db

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if credentials is None:
        raise errors.no_token()
    try:
        payload = decode_access_token(credentials.credentials)
    except pyjwt.PyJWTError:
        raise errors.invalid_token()

    user = await db.get(User, int(payload["sub"]))
    if user is None:
        raise errors.user_not_found()
    return user


async def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise errors.admin_only()
    return user


async def get_current_user_optional(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User | None:
    """토큰이 없거나 유효하지 않으면 401을 내지 않고 None(게스트)을 돌려준다.
    로그인 없이도 쓸 수 있는 엔드포인트(/api/analysis)에서 쓴다."""
    if credentials is None:
        return None
    try:
        payload = decode_access_token(credentials.credentials)
    except pyjwt.PyJWTError:
        return None
    return await db.get(User, int(payload["sub"]))
