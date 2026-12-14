from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Complex(Base):
    """AptListService4(단지 목록) + AptBasisInfoServiceV5(기본/상세 정보) 수집 결과.
    kaptCode가 PK다. 매매/전월세 실거래는 이름+법정동 일치로만 여기에 연결된다(아래 매칭 로직 참고)."""

    __tablename__ = "complexes"

    kapt_code: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    sigungu_code: Mapped[str | None] = mapped_column(String(5))
    bjd_code: Mapped[str | None] = mapped_column(String(10))
    address: Mapped[str | None] = mapped_column(String(300))
    road_address: Mapped[str | None] = mapped_column(String(300))
    households: Mapped[int | None] = mapped_column(Integer)
    built_date: Mapped[date | None] = mapped_column(Date)
    raw_basic: Mapped[dict | None] = mapped_column(JSON)
    raw_detail: Mapped[dict | None] = mapped_column(JSON)
    collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SaleTransaction(Base):
    """RTMSDataSvcAptTrade 원본 필드 그대로. 공식 API가 거래 고유ID를 주지 않으므로
    자연키 UNIQUE 제약으로 중복 수집을 막는다."""

    __tablename__ = "sale_transactions"
    __table_args__ = (
        UniqueConstraint(
            "sgg_cd", "umd_nm", "jibun", "apt_nm", "floor", "deal_year", "deal_month", "deal_day", "deal_amount",
            name="uq_sale_natural_key",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    complex_id: Mapped[str | None] = mapped_column(ForeignKey("complexes.kapt_code"))
    apt_nm: Mapped[str] = mapped_column(String(200), nullable=False)
    sgg_cd: Mapped[str] = mapped_column(String(5), nullable=False)
    umd_nm: Mapped[str | None] = mapped_column(String(100))
    jibun: Mapped[str | None] = mapped_column(String(50))
    build_year: Mapped[int | None] = mapped_column(Integer)
    exclu_use_ar: Mapped[float | None] = mapped_column(Numeric(7, 2))
    floor: Mapped[int | None] = mapped_column(Integer)
    deal_year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    deal_month: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    deal_day: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    deal_amount: Mapped[int] = mapped_column(Integer, nullable=False)  # 만원
    dealing_gbn: Mapped[str | None] = mapped_column(String(50))
    cdeal_type: Mapped[str | None] = mapped_column(String(20))
    cdeal_day: Mapped[str | None] = mapped_column(String(20))
    raw_response: Mapped[dict] = mapped_column(JSON, nullable=False)
    source_job_id: Mapped[int | None] = mapped_column(ForeignKey("collection_jobs.id"))
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RentTransaction(Base):
    """RTMSDataSvcAptRent 원본 필드 그대로. monthly_rent == 0 이면 전세, 아니면 월세
    (공식 API가 '전세/월세' 구분 필드를 따로 주지 않아 금액으로 구분하는 것이 유일하게 확인된 방법)."""

    __tablename__ = "rent_transactions"
    __table_args__ = (
        UniqueConstraint(
            "apt_seq", "floor", "deal_year", "deal_month", "deal_day", "deposit", "monthly_rent",
            name="uq_rent_natural_key",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    complex_id: Mapped[str | None] = mapped_column(ForeignKey("complexes.kapt_code"))
    apt_seq: Mapped[str | None] = mapped_column(String(50))
    apt_nm: Mapped[str] = mapped_column(String(200), nullable=False)
    sgg_cd: Mapped[str] = mapped_column(String(5), nullable=False)
    umd_nm: Mapped[str | None] = mapped_column(String(100))
    jibun: Mapped[str | None] = mapped_column(String(50))
    build_year: Mapped[int | None] = mapped_column(Integer)
    exclu_use_ar: Mapped[float | None] = mapped_column(Numeric(7, 2))
    floor: Mapped[int | None] = mapped_column(Integer)
    deal_year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    deal_month: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    deal_day: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    deposit: Mapped[int] = mapped_column(Integer, nullable=False)  # 만원
    monthly_rent: Mapped[int] = mapped_column(Integer, nullable=False)  # 만원, 전세면 0
    contract_type: Mapped[str | None] = mapped_column(String(20))
    contract_term: Mapped[str | None] = mapped_column(String(20))
    raw_response: Mapped[dict] = mapped_column(JSON, nullable=False)
    source_job_id: Mapped[int | None] = mapped_column(ForeignKey("collection_jobs.id"))
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OfficialPrice(Base):
    """브이월드 getApartHousingPriceAttr(공동주택가격 속성정보) 수집 결과.
    pnu(지번코드)는 kaptCode와 전혀 다른 체계라, 매매/전월세와 동일한 규칙
    (법정동코드 5자리 + 완전히 같은 이름, 정확히 하나만 걸릴 때만)으로 complexes와 연결한다."""

    __tablename__ = "official_prices"
    __table_args__ = (
        UniqueConstraint("pnu", "dong_nm", "ho_nm", "stdr_year", name="uq_official_price_natural_key"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    complex_id: Mapped[str | None] = mapped_column(ForeignKey("complexes.kapt_code"))
    pnu: Mapped[str] = mapped_column(String(19), nullable=False)
    ld_code: Mapped[str | None] = mapped_column(String(10))
    apt_nm: Mapped[str] = mapped_column(String(200), nullable=False)
    dong_nm: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    ho_nm: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    floor_nm: Mapped[str | None] = mapped_column(String(20))
    exclu_use_ar: Mapped[float | None] = mapped_column(Numeric(7, 2))
    stdr_year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    public_price: Mapped[int] = mapped_column(Integer, nullable=False)  # 만원 (원 단위 pblntfPc를 변환해서 저장)
    raw_response: Mapped[dict] = mapped_column(JSON, nullable=False)
    source_job_id: Mapped[int | None] = mapped_column(ForeignKey("collection_jobs.id"))
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CollectionJob(Base):
    """관리자 '데이터 수집'/'수집 이력'/'API 관리' 3개 화면의 공통 기반.
    call() 단계에서 파싱된 후보 데이터를 parsed_items에 임시로 담아두고,
    apply() 단계에서 그 job을 다시 읽어 실제 테이블에 반영한다(재호출 없이)."""

    __tablename__ = "collection_jobs"
    __table_args__ = (
        CheckConstraint("kind IN ('sale','rent','complex_list','complex_info','official_price')", name="ck_job_kind"),
        CheckConstraint("method IN ('자동','수동')", name="ck_job_method"),
        CheckConstraint("state IN ('previewed','applying','success','failed','warning')", name="ck_job_state"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    method: Mapped[str] = mapped_column(String(10), nullable=False, default="수동")
    state: Mapped[str] = mapped_column(String(20), nullable=False)
    request_params: Mapped[dict] = mapped_column(JSON, nullable=False)
    http_status: Mapped[int | None] = mapped_column(Integer)
    requested_count: Mapped[int | None] = mapped_column(Integer)
    added_count: Mapped[int | None] = mapped_column(Integer)
    updated_count: Mapped[int | None] = mapped_column(Integer)
    failed_count: Mapped[int | None] = mapped_column(Integer)
    error_title: Mapped[str | None] = mapped_column(String(200))
    error_detail: Mapped[str | None] = mapped_column(String(1000))
    raw_response: Mapped[str | None] = mapped_column(String)  # 원본 텍스트(XML/JSON) 그대로
    parsed_items: Mapped[list | None] = mapped_column(JSON)  # call()이 만든, apply()가 쓰는 정규화된 후보 리스트
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int | None] = mapped_column(Integer)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('user','admin')", name="ck_user_role"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    google_sub: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str | None] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(10), nullable=False, default="user")
    last_active_complex: Mapped[str | None] = mapped_column(ForeignKey("complexes.kapt_code"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UserFavoriteComplex(Base):
    __tablename__ = "user_favorite_complexes"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    complex_id: Mapped[str] = mapped_column(ForeignKey("complexes.kapt_code"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    preferred_dong: Mapped[str | None] = mapped_column(String(20))
    preferred_ho: Mapped[str | None] = mapped_column(String(20))


class AdminNotificationSettings(Base):
    __tablename__ = "admin_notification_settings"

    admin_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    failure: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    complete: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    weekly: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
