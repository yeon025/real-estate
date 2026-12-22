"""관리자 '사용자 관리' 화면이 쓰는 /api/admin/users*, /api/admin/guests/summary 테스트."""

from datetime import datetime, timedelta, timezone

from app.db.models import GuestAnalysisCall
from tests.conftest import auth_headers, make_complex, make_user


async def test_users_endpoints_reject_regular_user(client, db_session):
    user = await make_user(db_session, email="plain@example.com", role="user")
    res = await client.get("/api/admin/users", headers=auth_headers(user))
    assert res.status_code == 403


async def test_users_summary_counts_total_and_admin(client, db_session):
    # db_session은 실제 개발 DB를 세이브포인트로 감싼 것이라(tests/conftest.py 참고) 이미 다른 데이터가
    # 있을 수 있다 - 절대값이 아니라 "이 테스트가 추가한 만큼 늘었는지"로 비교한다.
    admin = await make_user(db_session, email="summary-admin@example.com", role="admin")
    before = (await client.get("/api/admin/users/summary", headers=auth_headers(admin))).json()

    await make_user(db_session, email="summary-user1@example.com")
    await make_user(db_session, email="summary-user2@example.com", role="admin")

    after = (await client.get("/api/admin/users/summary", headers=auth_headers(admin))).json()
    assert after["totalUsers"] == before["totalUsers"] + 2
    assert after["adminUsers"] == before["adminUsers"] + 1
    assert after["newUsers7d"] == before["newUsers7d"] + 2


async def test_users_list_includes_favorite_count_and_active_complex(client, db_session):
    admin = await make_user(db_session, email="list-admin@example.com", role="admin")
    user = await make_user(db_session, email="list-user@example.com")
    complex_a = await make_complex(db_session, kapt_code="UM_A", name="목록단지", sigungu_code="11680")

    await client.post("/api/complexes/favorites", json={"complexId": complex_a.kapt_code}, headers=auth_headers(user))
    await client.patch("/api/session/active-complex", json={"complexId": complex_a.kapt_code}, headers=auth_headers(user))

    res = await client.get("/api/admin/users?q=list-user", headers=auth_headers(admin))
    assert res.status_code == 200
    items = res.json()["items"]
    assert len(items) == 1
    assert items[0]["email"] == "list-user@example.com"
    assert items[0]["favoriteCount"] == 1
    assert items[0]["activeComplexName"] == "목록단지"


async def test_users_list_filters_by_role(client, db_session):
    admin = await make_user(db_session, email="role-admin@example.com", role="admin")
    await make_user(db_session, email="role-user@example.com", role="user")

    res = await client.get("/api/admin/users?role=admin", headers=auth_headers(admin))
    assert res.status_code == 200
    emails = {u["email"] for u in res.json()["items"]}
    assert "role-admin@example.com" in emails
    assert "role-user@example.com" not in emails


async def test_guests_summary_counts_today_and_top_ip_hashes(client, db_session):
    admin = await make_user(db_session, email="guest-admin@example.com", role="admin")
    before = (await client.get("/api/admin/guests/summary", headers=auth_headers(admin))).json()

    now = datetime.now(timezone.utc)
    db_session.add_all(
        [
            GuestAnalysisCall(ip_hash="hash-a" * 4, created_at=now),
            GuestAnalysisCall(ip_hash="hash-a" * 4, created_at=now),
            GuestAnalysisCall(ip_hash="hash-b" * 4, created_at=now),
            GuestAnalysisCall(ip_hash="hash-old" * 4, created_at=now - timedelta(days=40)),  # 30일보다 오래됨 -> 추이에서 제외
        ]
    )
    await db_session.commit()

    res = await client.get("/api/admin/guests/summary", headers=auth_headers(admin))
    assert res.status_code == 200
    body = res.json()
    # db_session은 실제 개발 DB라(tests/conftest.py 참고) 이미 다른 데이터가 있을 수 있어 절대값 대신 증가분으로 비교한다.
    assert body["callsToday"] == before["callsToday"] + 3
    before_trend_total = sum(d["count"] for d in before["dailyTrend"])
    assert sum(d["count"] for d in body["dailyTrend"]) == before_trend_total + 3  # 40일 전 기록은 30일 추이 창 밖
    top = {row["ipHashPrefix"]: row["count"] for row in body["topIpHashes"]}
    assert top["hash-ahash"] == 2
