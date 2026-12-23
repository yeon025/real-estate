from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Complex(Base):
    """AptListService4(단지 목록) + AptBasisInfoServiceV5(기본 정보) 수집 결과.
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
    sale_type: Mapped[str | None] = mapped_column(String(20))
    raw_basic: Mapped[dict | None] = mapped_column(JSON)
    collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Apartment(Base):
    """실거래 API가 거래마다 반복해서 주는 '건물 정보'를 한 번만 저장한다 (용량 절감).
    건물은 수백 개인데 거래는 수십만 행이라, 거래 테이블에 건물 정보를 매번 넣으면 행당 60B 가까이 낭비된다.

    식별 규칙은 기존 거래 테이블의 자연키와 같다:
    - 전월세는 공식 API의 apt_seq(건물 고유코드)로 식별한다. 건물 이름이 바뀌어도 같은 건물로 묶인다.
    - apt_seq가 없는 경우(매매 전부, 전월세 일부)는 (시군구, 법정동, 지번, 건물명)으로 식별하고 apt_seq는 ''이다.
    NULL은 유니크 비교에서 서로 다른 값으로 취급되므로, 비교에 쓰는 컬럼은 NULL 대신 ''로 저장한다.
    complex_id(K-apt 단지 연결)도 건물 단위로 한 번만 가진다 - 재매칭이 거래 수만 행 대신 건물 몇 행 갱신으로 끝난다."""

    __tablename__ = "apartments"
    __table_args__ = (
        Index("uq_apartments_seq", "apt_seq", unique=True, postgresql_where=text("apt_seq <> ''")),
        Index(
            "uq_apartments_name", "sgg_cd", "umd_nm", "jibun", "apt_nm", unique=True, postgresql_where=text("apt_seq = ''")
        ),
        Index("ix_apartments_complex_id", "complex_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    apt_seq: Mapped[str] = mapped_column(String(50), nullable=False, default="", server_default="")
    sgg_cd: Mapped[str] = mapped_column(String(5), nullable=False)
    umd_nm: Mapped[str] = mapped_column(String(100), nullable=False, default="", server_default="")
    jibun: Mapped[str] = mapped_column(String(50), nullable=False, default="", server_default="")
    apt_nm: Mapped[str] = mapped_column(String(200), nullable=False)
    build_year: Mapped[int | None] = mapped_column(Integer)
    complex_id: Mapped[str | None] = mapped_column(ForeignKey("complexes.kapt_code"))


class SaleTransaction(Base):
    """RTMSDataSvcAptTrade 원본 필드. 건물 정보(이름/법정동/지번/준공연도/단지 연결)는 apartments에 있다.
    공식 API가 거래 고유ID를 주지 않으므로 자연키 UNIQUE 제약으로 중복 수집을 막는다."""

    __tablename__ = "sale_transactions"
    __table_args__ = (
        UniqueConstraint(
            "apartment_id", "floor", "deal_year", "deal_month", "deal_day", "deal_amount",
            name="uq_sale_natural_key",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    apartment_id: Mapped[int] = mapped_column(ForeignKey("apartments.id"), nullable=False)
    sgg_cd: Mapped[str] = mapped_column(String(5), nullable=False)  # 시군구 집계 편의를 위해 거래에도 둔다
    exclu_use_ar: Mapped[float | None] = mapped_column(Numeric(7, 2))
    floor: Mapped[int | None] = mapped_column(Integer)
    deal_year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    deal_month: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    deal_day: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    deal_amount: Mapped[int] = mapped_column(Integer, nullable=False)  # 만원
    dealing_gbn: Mapped[str | None] = mapped_column(String(50))
    cdeal_type: Mapped[str | None] = mapped_column(String(20))
    cdeal_day: Mapped[str | None] = mapped_column(String(20))
    source_job_id: Mapped[int | None] = mapped_column(ForeignKey("collection_jobs.id"))
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RentTransaction(Base):
    """RTMSDataSvcAptRent 원본 필드. 건물 정보는 apartments에 있다. monthly_rent == 0 이면 전세, 아니면 월세
    (공식 API가 '전세/월세' 구분 필드를 따로 주지 않아 금액으로 구분하는 것이 유일하게 확인된 방법)."""

    __tablename__ = "rent_transactions"
    __table_args__ = (
        UniqueConstraint(
            "apartment_id", "floor", "deal_year", "deal_month", "deal_day", "deposit", "monthly_rent",
            name="uq_rent_natural_key",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    apartment_id: Mapped[int] = mapped_column(ForeignKey("apartments.id"), nullable=False)
    sgg_cd: Mapped[str] = mapped_column(String(5), nullable=False)
    exclu_use_ar: Mapped[float | None] = mapped_column(Numeric(7, 2))
    floor: Mapped[int | None] = mapped_column(Integer)
    deal_year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    deal_month: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    deal_day: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    deposit: Mapped[int] = mapped_column(Integer, nullable=False)  # 만원
    monthly_rent: Mapped[int] = mapped_column(Integer, nullable=False)  # 만원, 전세면 0
    contract_type: Mapped[str | None] = mapped_column(String(20))
    contract_term: Mapped[str | None] = mapped_column(String(20))
    source_job_id: Mapped[int | None] = mapped_column(ForeignKey("collection_jobs.id"))
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CollectionJob(Base):
    """관리자 '데이터 수집'/'수집 이력'/'API 관리' 3개 화면의 공통 기반.
    call() 단계에서 파싱된 후보 데이터를 parsed_items에 임시로 담아두고,
    apply() 단계에서 그 job을 다시 읽어 실제 테이블에 반영한다(재호출 없이)."""

    __tablename__ = "collection_jobs"
    __table_args__ = (
        CheckConstraint("kind IN ('sale','rent','complex_list','complex_info','official_price','rematch')", name="ck_job_kind"),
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


class GuestAnalysisCall(Base):
    """게스트(비로그인) 사용자의 /api/analysis 호출 1건당 1행. 원본 IP는 저장하지 않고
    해시만 남겨, 같은 해시의 최근 N분/하루 건수를 세어 레이트리밋을 건다."""

    __tablename__ = "guest_analysis_calls"
    __table_args__ = (Index("ix_guest_analysis_calls_ip_hash_created_at", "ip_hash", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ip_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AdminNotificationSettings(Base):
    __tablename__ = "admin_notification_settings"

    admin_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    failure: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    complete: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    weekly: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
