"""여러 라우터/분석 코드가 공유하는 거래 조회 조건."""

from sqlalchemy import select

from app.db.models import Apartment


def of_complex(model, complex_id: str):
    """거래(SaleTransaction/RentTransaction) 중 특정 단지(complexes.kapt_code)에 연결된 건물의 거래만 고르는 조건.
    단지 연결(complex_id)은 거래가 아니라 apartments가 가지고 있다."""
    return model.apartment_id.in_(select(Apartment.id).where(Apartment.complex_id == complex_id))
