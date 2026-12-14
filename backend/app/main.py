import sys

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers import admin, auth, complexes
from app.services import (
    apartment_info_service,
    apartment_rent_service,
    apartment_sale_service,
    complex_service,
    official_price_service,
)

app = FastAPI(
    title="APT Analytics API",
    description="국토교통부 3종 + 브이월드 1종 공식 API 연동 테스트 엔드포인트, 그리고 실제 DB 기반 사용자/관리자 API",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(complexes.router)
app.include_router(admin.router)


@app.get("/")
def root() -> dict:
    return {"message": "APT Analytics API 연동 테스트 서버. /docs 에서 Swagger UI를 사용하세요."}


@app.get("/api/test/complexes")
async def test_complexes(sigungu_code: str = "11680", page_no: int = 1, num_of_rows: int = 10) -> dict:
    """국토교통부 공동주택 단지 목록제공 서비스 (AptListService4). 기본값은 강남구(11680)."""
    return await complex_service.get_apartment_complexes(sigungu_code, page_no, num_of_rows)


@app.get("/api/test/sales")
async def test_sales(lawd_cd: str = "11680", deal_ymd: str = "202409", page_no: int = 1, num_of_rows: int = 10) -> dict:
    """국토교통부 아파트 매매 실거래가 자료 (RTMSDataSvcAptTrade)."""
    return await apartment_sale_service.get_apartment_sales(lawd_cd, deal_ymd, page_no, num_of_rows)


@app.get("/api/test/rents")
async def test_rents(lawd_cd: str = "11680", deal_ymd: str = "202409", page_no: int = 1, num_of_rows: int = 10) -> dict:
    """국토교통부 아파트 전월세 실거래가 자료 (RTMSDataSvcAptRent)."""
    return await apartment_rent_service.get_apartment_rents(lawd_cd, deal_ymd, page_no, num_of_rows)


@app.get("/api/test/apartment-info")
async def test_apartment_info(kapt_code: str = "A10027875", detail: bool = False) -> dict:
    """국토교통부 공동주택 기본 정보제공 서비스 (AptBasisInfoServiceV5).
    detail=False 면 기본 정보조회, detail=True 면 상세 정보조회."""
    return await apartment_info_service.get_apartment_info(kapt_code, detail)


@app.get("/api/test/official-prices")
async def test_official_prices(
    pnu: str,
    dong_nm: str | None = None,
    ho_nm: str | None = None,
    std_year: str | None = None,
) -> dict:
    """브이월드 공동주택가격 속성정보 조회 (getApartHousingPriceAttr). pnu는 19자리 지번 코드."""
    return await official_price_service.get_official_price(pnu, dong_nm, ho_nm, std_year)
