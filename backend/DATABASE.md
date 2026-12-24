# 데이터베이스 테이블 목록

PostgreSQL 16, SQLAlchemy 모델 `app/db/models.py` 기준. 총 8개 테이블.

---

## 테이블 관계

```mermaid
erDiagram
    COMPLEXES ||--o{ APARTMENTS : "complex_id (nullable)"
    APARTMENTS ||--o{ SALE_TRANSACTIONS : "apartment_id"
    APARTMENTS ||--o{ RENT_TRANSACTIONS : "apartment_id"
    COMPLEXES ||--o{ USERS : "last_active_complex (nullable)"
    COMPLEXES ||--o{ USER_FAVORITE_COMPLEXES : "complex_id"
    USERS ||--o{ USER_FAVORITE_COMPLEXES : "user_id"
    COLLECTION_JOBS ||--o{ SALE_TRANSACTIONS : "source_job_id (nullable)"
    COLLECTION_JOBS ||--o{ RENT_TRANSACTIONS : "source_job_id (nullable)"

    COMPLEXES {
        varchar kapt_code PK
        varchar name
        varchar sigungu_code
        varchar bjd_code
        integer households
        date built_date
        varchar sale_type
    }
    APARTMENTS {
        integer id PK
        varchar apt_seq
        varchar sgg_cd
        varchar apt_nm
        varchar complex_id FK
    }
    SALE_TRANSACTIONS {
        integer apartment_id PK, FK
        integer floor PK
        smallint deal_year PK
        smallint deal_month PK
        smallint deal_day PK
        integer deal_amount PK
        varchar sgg_cd
        numeric exclu_use_ar
    }
    RENT_TRANSACTIONS {
        integer apartment_id PK, FK
        integer floor PK
        smallint deal_year PK
        smallint deal_month PK
        smallint deal_day PK
        integer deposit PK
        integer monthly_rent PK
    }
    COLLECTION_JOBS {
        bigint id PK
        varchar kind
        varchar state
        json parsed_items
    }
    USERS {
        bigint id PK
        varchar google_sub
        varchar role
        varchar last_active_complex FK
    }
    USER_FAVORITE_COMPLEXES {
        bigint user_id PK, FK
        varchar complex_id PK, FK
        varchar preferred_dong
        varchar preferred_ho
    }
    GUEST_ANALYSIS_CALLS {
        bigint id PK
        varchar ip_hash
        timestamptz created_at
    }
```

---

## `complexes`

단지 마스터. `AptListService4`(단지 목록) + `AptBasisInfoServiceV5`(기본/상세 정보) 수집 결과로 채워진다.

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `kapt_code` | `varchar(32)` PK | 공식 API의 `kaptCode` |
| `name` | `varchar(200)` NOT NULL | `kaptName` |
| `sigungu_code` | `varchar(5)` | 시군구 코드 |
| `bjd_code` | `varchar(10)` | 법정동 코드 |
| `address` | `varchar(300)` | `kaptAddr` |
| `road_address` | `varchar(300)` | `doroJuso` |
| `households` | `integer` | `kaptdaCnt` |
| `built_date` | `date` | `kaptUsedate` 파싱 |
| `sale_type` | `varchar(20)` | `codeSaleNm`(분양 / 임대 등) |
| `raw_basic` | `json` | `getAphusBassInfoV5` 원본(정규화된 필드만) |
| `collected_at` | `timestamptz` | |
| `updated_at` | `timestamptz` NOT NULL, default `now()` | |

---

## `apartments`

실거래 API가 거래마다 반복해서 주는 건물 정보를 한 번만 저장한다. 단지(`complexes`) 연결도 건물 단위로 한 번만 가진다.

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `id` | `serial` PK | |
| `apt_seq` | `varchar(50)` NOT NULL, default `''` | 전월세 API 건물 고유코드 (매매와 다른 체계, `kaptCode`와도 다름). 없으면 `''` |
| `sgg_cd` | `varchar(5)` NOT NULL | |
| `umd_nm` | `varchar(100)` NOT NULL, default `''` | 읍/면/동 명 |
| `jibun` | `varchar(50)` NOT NULL, default `''` | 지번 |
| `apt_nm` | `varchar(200)` NOT NULL | |
| `build_year` | `integer` | |
| `complex_id` | `varchar(32)` FK → `complexes.kapt_code`, nullable | 매칭 안 되면 `NULL` |

부분 UNIQUE: `apt_seq <> ''`이면 `(apt_seq)`(`uq_apartments_seq`), `apt_seq = ''`이면 `(sgg_cd, umd_nm, jibun, apt_nm)`(`uq_apartments_name`)

인덱스: `ix_apartments_complex_id (complex_id)`

---

## `sale_transactions`

매매 실거래 (`RTMSDataSvcAptTrade` 원본 필드 그대로).

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `apartment_id` | `integer` PK, FK → `apartments.id` NOT NULL | 건물 정보(이름/법정동/지번/준공연도/단지 연결)는 `apartments`에 있다 |
| `floor` | `integer` PK NOT NULL | |
| `deal_year` / `deal_month` / `deal_day` | `smallint` PK NOT NULL | |
| `deal_amount` | `integer` PK NOT NULL | 만원 단위 (원본은 `"172,500"` 문자열) |
| `sgg_cd` | `varchar(5)` NOT NULL | |
| `exclu_use_ar` | `numeric(7,2)` | 전용면적 |
| `dealing_gbn` | `varchar(50)` | 거래 유형 (중개거래 / 직거래) |
| `cdeal_type` | `varchar(20)` | 계약 해제 여부 (O면 해제된 거래) |
| `cdeal_day` | `varchar(20)` | 해제 신고일 |
| `source_job_id` | `bigint` FK → `collection_jobs.id`, nullable | |
| `collected_at` | `timestamptz` NOT NULL, default `now()` | |

PK (복합): `(apartment_id, floor, deal_year, deal_month, deal_day, deal_amount)` — 공식 API가 거래 고유ID를 안 줘서 자연키를 그대로 PK로 쓴다 (surrogate id 없음)

인덱스: `ix_sale_transactions_sgg_cd (sgg_cd)`

---

## `rent_transactions`

전월세 실거래 (`RTMSDataSvcAptRent` 원본 필드 그대로). `monthly_rent == 0`이면 전세, 아니면 월세.

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `apartment_id` | `integer` PK, FK → `apartments.id` NOT NULL | |
| `floor` | `integer` PK NOT NULL | |
| `deal_year` / `deal_month` / `deal_day` | `smallint` PK NOT NULL | |
| `deposit` | `integer` PK NOT NULL | 만원 |
| `monthly_rent` | `integer` PK NOT NULL | 만원, 전세면 0 |
| `sgg_cd` | `varchar(5)` NOT NULL | |
| `exclu_use_ar` | `numeric(7,2)` | |
| `contract_type` | `varchar(20)` | 계약 구분 (신규 / 갱신) |
| `contract_term` | `varchar(20)` | 계약 기간 |
| `source_job_id` | `bigint` FK → `collection_jobs.id`, nullable | |
| `collected_at` | `timestamptz` NOT NULL, default `now()` | |

PK (복합): `(apartment_id, floor, deal_year, deal_month, deal_day, deposit, monthly_rent)` — 공식 API가 거래 고유ID를 안 줘서 자연키를 그대로 PK로 쓴다 (surrogate id 없음)

인덱스: `ix_rent_transactions_sgg_cd (sgg_cd)`

---

## `collection_jobs`

관리자 "데이터 수집"/"수집 이력"/"API 관리" 3개 화면의 공통 기반.

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `id` | `bigserial` PK | |
| `kind` | `varchar(20)` NOT NULL | CHECK `IN ('sale','rent','complex_list','complex_info','official_price','rematch')` |
| `method` | `varchar(10)` NOT NULL, default `'수동'` | CHECK `IN ('자동','수동')` |
| `state` | `varchar(20)` NOT NULL | CHECK `IN ('previewed','applying','success','failed','warning')` |
| `request_params` | `json` NOT NULL | |
| `http_status` | `integer` | |
| `requested_count` / `added_count` / `updated_count` / `failed_count` | `integer` | |
| `error_title` | `varchar(200)` | |
| `error_detail` | `varchar(1000)` | |
| `raw_response` | `text` | 원본 텍스트(XML/JSON) 그대로 |
| `parsed_items` | `json` | `call()`이 만든, `apply()`가 쓰는 정규화된 후보 리스트 |
| `requested_at` | `timestamptz` NOT NULL | |
| `responded_at` | `timestamptz` | |
| `duration_ms` | `integer` | |

---

## `users`

Google OAuth 사용자.

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `id` | `bigserial` PK | |
| `google_sub` | `varchar(64)` NOT NULL, UNIQUE | Google OAuth `sub` 클레임(사용자 고유 ID) |
| `email` | `varchar(255)` NOT NULL | |
| `name` | `varchar(100)` | |
| `role` | `varchar(10)` NOT NULL, default `'user'` | CHECK `IN ('user','admin')` |
| `last_active_complex` | `varchar(32)` FK → `complexes.kapt_code`, nullable | |
| `created_at` | `timestamptz` NOT NULL, default `now()` | |

---

## `user_favorite_complexes`

관심 단지 (복합 PK, `users`×`complexes` 다대다).

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `user_id` | `bigint` FK → `users.id` ON DELETE CASCADE, PK | |
| `complex_id` | `varchar(32)` FK → `complexes.kapt_code`, PK | |
| `created_at` | `timestamptz` NOT NULL, default `now()` | |
| `preferred_dong` | `varchar(20)`, nullable | 공시가격 조회용 선호 동 |
| `preferred_ho` | `varchar(20)`, nullable | 공시가격 조회용 선호 호 |

---

## `guest_analysis_calls`

게스트(비로그인) 사용자의 `POST /api/analysis` 호출 1건당 1행.

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `id` | `bigserial` PK | |
| `ip_hash` | `varchar(64)` NOT NULL | 클라이언트 IP의 해시값. 원본 IP는 저장하지 않음 |
| `created_at` | `timestamptz` NOT NULL, default `now()` | |

인덱스: `ix_guest_analysis_calls_ip_hash_created_at (ip_hash, created_at)`
