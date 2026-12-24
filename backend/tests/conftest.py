import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt import create_access_token
from app.db.models import Apartment, Complex, User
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


async def make_complex(
    db_session: AsyncSession,
    *,
    kapt_code: str,
    name: str,
    sigungu_code: str,
    address: str | None = None,
    built_date=None,
) -> Complex:
    c = Complex(
        kapt_code=kapt_code,
        name=name,
        sigungu_code=sigungu_code,
        bjd_code=sigungu_code + "00000",
        address=address,
        built_date=built_date,
    )
    db_session.add(c)
    await db_session.commit()
    await db_session.refresh(c)
    return c


async def make_apartment(
    db_session: AsyncSession,
    *,
    complex_id: str | None,
    apt_nm: str = "테스트단지",
    sgg_cd: str = "11680",
    umd_nm: str = "개포동",
    jibun: str = "1",
    apt_seq: str = "",
) -> Apartment:
    """테스트용 건물을 만들거나(없으면) 가져온다. 거래 데이터는 건물(apartments)에 연결돼야 저장된다."""
    stmt = select(Apartment).where(Apartment.apt_seq == apt_seq) if apt_seq else select(Apartment).where(
        Apartment.apt_seq == "", Apartment.sgg_cd == sgg_cd, Apartment.umd_nm == umd_nm, Apartment.jibun == jibun,
        Apartment.apt_nm == apt_nm,
    )
    apartment = (await db_session.execute(stmt)).scalar_one_or_none()
    if apartment is None:
        apartment = Apartment(
            apt_seq=apt_seq, sgg_cd=sgg_cd, umd_nm=umd_nm, jibun=jibun, apt_nm=apt_nm, complex_id=complex_id
        )
        db_session.add(apartment)
        await db_session.flush()
    return apartment
