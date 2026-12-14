"""Google OAuth 코드 교환 로직의 단위 테스트. 실제 Google 서버 대신 httpx.MockTransport로
토큰/유저정보 엔드포인트를 흉내낸다 - 실제 자격증명(GOOGLE_CLIENT_ID/SECRET)이 없어도 로직만 검증한다.
진짜 Google과의 왕복은 이 테스트로 보장되지 않는다 (README/최종 보고에 명시)."""

import httpx
import pytest

from app.auth.google import GoogleAuthError, exchange_code_for_profile


def _make_client(token_response: dict | None, token_status: int, userinfo_response: dict | None, userinfo_status: int):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/token"):
            return httpx.Response(token_status, json=token_response or {})
        return httpx.Response(userinfo_status, json=userinfo_response or {})

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_exchange_code_for_profile_success():
    client = _make_client(
        token_response={"access_token": "fake-access-token"},
        token_status=200,
        userinfo_response={"sub": "1234567890", "email": "person@example.com", "name": "홍길동"},
        userinfo_status=200,
    )
    profile = await exchange_code_for_profile("fake-code", client=client)
    assert profile == {"sub": "1234567890", "email": "person@example.com", "name": "홍길동"}


async def test_exchange_code_for_profile_token_endpoint_error():
    client = _make_client(token_response={"error": "invalid_grant"}, token_status=400, userinfo_response=None, userinfo_status=200)
    with pytest.raises(GoogleAuthError):
        await exchange_code_for_profile("bad-code", client=client)


async def test_exchange_code_for_profile_missing_access_token():
    client = _make_client(token_response={}, token_status=200, userinfo_response=None, userinfo_status=200)
    with pytest.raises(GoogleAuthError):
        await exchange_code_for_profile("code", client=client)


async def test_exchange_code_for_profile_userinfo_incomplete():
    client = _make_client(
        token_response={"access_token": "ok"},
        token_status=200,
        userinfo_response={"email": "no-sub@example.com"},  # sub 없음
        userinfo_status=200,
    )
    with pytest.raises(GoogleAuthError):
        await exchange_code_for_profile("code", client=client)
