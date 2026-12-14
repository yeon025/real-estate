import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt import create_access_token
from app.db.models import Complex, User
from app.db.session import engine, get_db
from app.main import app


@pytest_asyncio.fixture
async def db_session():
    """실제 DB(.env의 DATABASE_URL)에 연결하되, 세이브포인트로 감싸서 테스트가 끝나면
    전부 롤백한다 - 테스트가 실제 데이터를 남기거나 지우지 않는다."""
    async with engine.connect() as conn:
        await conn.begin()
        async with AsyncSession(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False) as session:
            yield session
        await conn.rollback()


@pytest_asyncio.fixture
async def client(db_session: AsyncSession):
    async def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


async def make_user(db_session: AsyncSession, *, email: str, role: str = "user") -> User:
    user = User(google_sub=f"test-sub-{email}", email=email, name=email.split("@")[0], role=role)
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


def auth_headers(user: User) -> dict:
    token = create_access_token(user_id=user.id, role=user.role)
    return {"Authorization": f"Bearer {token}"}


async def make_complex(db_session: AsyncSession, *, kapt_code: str, name: str, sigungu_code: str) -> Complex:
    c = Complex(kapt_code=kapt_code, name=name, sigungu_code=sigungu_code, bjd_code=sigungu_code + "00000")
    db_session.add(c)
    await db_session.commit()
    await db_session.refresh(c)
    return c
