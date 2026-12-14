"""Google OAuth 2.0 authorization-code 플로우.
실제 Google 자격증명(GOOGLE_CLIENT_ID/SECRET)이 없으면 당연히 실제 Google 서버와의
왕복은 검증할 수 없다 - 이 모듈의 단위 테스트는 httpx 응답을 모킹해서 "코드 교환 로직 자체"만 검증한다.
"""

import httpx

from app.config import settings

AUTHORIZATION_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
USERINFO_ENDPOINT = "https://openidconnect.googleapis.com/v1/userinfo"


def build_authorization_url(state: str) -> str:
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "access_type": "online",
        "prompt": "select_account",
    }
    query = "&".join(f"{k}={httpx.QueryParams({k: v})[k]}" for k, v in params.items())
    return f"{AUTHORIZATION_ENDPOINT}?{query}"


class GoogleAuthError(Exception):
    pass


async def exchange_code_for_profile(code: str, client: httpx.AsyncClient | None = None) -> dict:
    """authorization code -> (access_token 교환) -> userinfo 조회.
    반환값: {"sub": ..., "email": ..., "name": ...}
    """
    owns_client = client is None
    client = client or httpx.AsyncClient(timeout=10)
    try:
        token_response = await client.post(
            TOKEN_ENDPOINT,
            data={
                "code": code,
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "redirect_uri": settings.GOOGLE_REDIRECT_URI,
                "grant_type": "authorization_code",
            },
        )
        if token_response.status_code != 200:
            raise GoogleAuthError(f"token exchange failed: {token_response.status_code} {token_response.text}")
        token_data = token_response.json()
        access_token = token_data.get("access_token")
        if not access_token:
            raise GoogleAuthError(f"no access_token in response: {token_data}")

        userinfo_response = await client.get(
            USERINFO_ENDPOINT,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if userinfo_response.status_code != 200:
            raise GoogleAuthError(f"userinfo fetch failed: {userinfo_response.status_code} {userinfo_response.text}")
        profile = userinfo_response.json()
        if not profile.get("sub") or not profile.get("email"):
            raise GoogleAuthError(f"incomplete profile: {profile}")
        return {"sub": profile["sub"], "email": profile["email"], "name": profile.get("name")}
    finally:
        if owns_client:
            await client.aclose()
