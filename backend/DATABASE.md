# 데이터베이스 테이블 목록

PostgreSQL 16, SQLAlchemy 모델 `app/db/models.py` 기준. 마이그레이션은 `alembic/versions/`에 3개 리비전으로 적용되어 있다(`90499b260aff` 초기 스키마 → `b9106aa56cdb` `official_prices` 추가 → `c3f7a1d4e9b2` `user_favorite_complexes` 컬럼 추가). 총 8개 테이블.

모델이 바뀌면 이 문서도 같이 고칠 것 — 자동 생성되지 않는다.

---

## 테이블 관계

```mermaid
erDiagram
    COMPLEXES ||--o{ SALE_TRANSACTIONS : "complex_id (nullable)"
    COMPLEXES ||--o{ RENT_TRANSACTIONS : "complex_id (nullable)"
    COMPLEXES ||--o{ OFFICIAL_PRICES : "complex_id (nullable)"
    COMPLEXES ||--o{ USERS : "last_active_complex (nullable)"
    COMPLEXES ||--o{ USER_FAVORITE_COMPLEXES : "complex_id"
    USERS ||--o{ USER_FAVORITE_COMPLEXES : "user_id"
    USERS ||--o| ADMIN_NOTIFICATION_SETTINGS : "admin_user_id"
    COLLECTION_JOBS ||--o{ SALE_TRANSACTIONS : "source_job_id (nullable)"
    COLLECTION_JOBS ||--o{ RENT_TRANSACTIONS : "source_job_id (nullable)"
    COLLECTION_JOBS ||--o{ OFFICIAL_PRICES : "source_job_id (nullable)"

    COMPLEXES {
        varchar kapt_code PK
        varchar name
        varchar sigungu_code
        varchar bjd_code
        integer households
        date built_date
    }
    SALE_TRANSACTIONS {
        bigint id PK
        varchar complex_id FK
        varchar apt_nm
        varchar sgg_cd
        numeric exclu_use_ar
        integer deal_amount
    }
    RENT_TRANSACTIONS {
        bigint id PK
        varchar complex_id FK
        varchar apt_seq
        integer deposit
        integer monthly_rent
    }
    OFFICIAL_PRICES {
        bigint id PK
        varchar complex_id FK
        varchar pnu
        varchar dong_nm
        varchar ho_nm
        integer public_price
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
    ADMIN_NOTIFICATION_SETTINGS {
        bigint admin_user_id PK, FK
        boolean failure
        boolean complete
        boolean weekly
    }
```

**단지 매칭 규칙**: 매매·전월세·공시가격 전부 공식 API가 `kaptCode`를 안 줘서, 수집 시점엔 `complex_id`가 비어 있는 채로 원본을 먼저 그대로 적재한다. 이후 "법정동코드 5자리 + 완전히 같은 이름"으로 `complexes`를 찾아, **정확히 하나만** 걸릴 때만 `complex_id`를 채운다 — 0개(이름 표기 차이 등)나 2개 이상(동명 단지) 걸리면 불확실하다고 보고 `NULL`로 남긴다. 그래서 세 테이블의 `complex_id`는 전부 nullable이고, 수집은 매칭 실패와 무관하게 항상 성공한다.

`official_prices`는 예외적으로 사용자 화면이 직접 읽지 않는다 — 관리자 수집 이력용으로만 쓰이고, 사용자 공시가격 조회는 브이월드를 그때그때 호출한다(해당 테이블 설명 참고).

---

## `complexes`

단지 마스터. `AptListService4`(단지 목록) + `AptBasisInfoServiceV5`(기본/상세 정보) 수집 결과로 채워진다. PK가 공식 API의 `kaptCode`라서, 그걸 안 주는 매매/전월세 실거래는 이름+법정동 일치로만 여기에 연결된다(위 "테이블 관계"의 단지 매칭 규칙 참고).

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
| `raw_basic` | `json` | `getAphusBassInfoV5` 원본 |
| `raw_detail` | `json` | `getAphusDtlInfoV5` 원본 |
| `collected_at` | `timestamptz` | |
| `updated_at` | `timestamptz` NOT NULL, default `now()` | |

---

## `sale_transactions`

매매 실거래 (`RTMSDataSvcAptTrade` 원본 필드 그대로). 공식 API가 거래 고유 ID를 주지 않아서, 자연키 복합 `UNIQUE` 제약(`uq_sale_natural_key`)으로 중복 수집을 막는다.

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `id` | `bigserial` PK | |
| `complex_id` | `varchar(32)` FK → `complexes.kapt_code`, nullable | 매칭 안 되면 `NULL` |
| `apt_nm` | `varchar(200)` NOT NULL | |
| `sgg_cd` | `varchar(5)` NOT NULL | |
| `umd_nm` | `varchar(100)` | |
| `jibun` | `varchar(50)` | |
| `build_year` | `integer` | |
| `exclu_use_ar` | `numeric(7,2)` | 전용면적 |
| `floor` | `integer` | |
| `deal_year` / `deal_month` / `deal_day` | `smallint` NOT NULL | |
| `deal_amount` | `integer` NOT NULL | 만원 단위 (원본은 `"172,500"` 문자열) |
| `dealing_gbn` | `varchar(50)` | |
| `cdeal_type` / `cdeal_day` | `varchar(20)` | |
| `raw_response` | `json` NOT NULL | |
| `source_job_id` | `bigint` FK → `collection_jobs.id`, nullable | |
| `collected_at` | `timestamptz` NOT NULL, default `now()` | |

`UNIQUE (sgg_cd, umd_nm, jibun, apt_nm, floor, deal_year, deal_month, deal_day, deal_amount)`

---

## `rent_transactions`

전월세 실거래 (`RTMSDataSvcAptRent` 원본 필드 그대로). `monthly_rent == 0`이면 전세, 아니면 월세 — 공식 API가 전세/월세 구분 필드를 따로 안 줘서 금액으로만 구분한다.

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `id` | `bigserial` PK | |
| `complex_id` | `varchar(32)` FK → `complexes.kapt_code`, nullable | |
| `apt_seq` | `varchar(50)` | 전월세 API 고유 식별자 (매매와 다른 체계, `kaptCode`와도 다름) |
| `apt_nm` | `varchar(200)` NOT NULL | |
| `sgg_cd` | `varchar(5)` NOT NULL | |
| `umd_nm` | `varchar(100)` | |
| `jibun` | `varchar(50)` | |
| `build_year` | `integer` | |
| `exclu_use_ar` | `numeric(7,2)` | |
| `floor` | `integer` | |
| `deal_year` / `deal_month` / `deal_day` | `smallint` NOT NULL | |
| `deposit` | `integer` NOT NULL | 만원 |
| `monthly_rent` | `integer` NOT NULL | 만원, 전세면 0 |
| `contract_type` / `contract_term` | `varchar(20)` | |
| `raw_response` | `json` NOT NULL | |
| `source_job_id` | `bigint` FK → `collection_jobs.id`, nullable | |
| `collected_at` | `timestamptz` NOT NULL, default `now()` | |

`UNIQUE (apt_seq, floor, deal_year, deal_month, deal_day, deposit, monthly_rent)`

---

## `official_prices`

브이월드 `getApartHousingPriceAttr`(공동주택가격 속성정보) 수집 결과. **관리자 "데이터 수집" 파이프라인(call→apply)으로 들어온 기록 전용** — 사용자 화면의 공시가격 조회(`GET /api/complexes/{id}/official-price/units`·`/history`)는 이 테이블을 읽지 않고 브이월드를 그때그때 직접 호출한다. `pnu`(지번코드)는 `kaptCode`와 전혀 다른 체계라 매매/전월세와 동일한 규칙(법정동코드 5자리 + 완전히 같은 이름, 정확히 하나만 걸릴 때)으로 `complexes`와 연결한다.

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `id` | `bigserial` PK | |
| `complex_id` | `varchar(32)` FK → `complexes.kapt_code`, nullable | |
| `pnu` | `varchar(19)` NOT NULL | |
| `ld_code` | `varchar(10)` | |
| `apt_nm` | `varchar(200)` NOT NULL | `aphusNm` |
| `dong_nm` / `ho_nm` | `varchar(20)` NOT NULL, default `''` | |
| `floor_nm` | `varchar(20)` | |
| `exclu_use_ar` | `numeric(7,2)` | `prvuseAr` |
| `stdr_year` | `smallint` NOT NULL | |
| `public_price` | `integer` NOT NULL | 만원 (원본 `pblntfPc`는 원 단위라 변환해서 저장) |
| `raw_response` | `json` NOT NULL | |
| `source_job_id` | `bigint` FK → `collection_jobs.id`, nullable | |
| `collected_at` | `timestamptz` NOT NULL, default `now()` | |

`UNIQUE (pnu, dong_nm, ho_nm, stdr_year)`

---

## `collection_jobs`

관리자 "데이터 수집"/"수집 이력"/"API 관리" 3개 화면의 공통 기반. `call()` 단계가 파싱된 후보를 `parsed_items`에 임시로 담아두고, `apply()` 단계가 그 job을 다시 읽어 실제 테이블에 반영한다(재호출 없이).

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `id` | `bigserial` PK | |
| `kind` | `varchar(20)` NOT NULL | CHECK `IN ('sale','rent','complex_list','complex_info','official_price')` |
| `method` | `varchar(10)` NOT NULL, default `'수동'` | CHECK `IN ('자동','수동')` (자동 수집 스케줄러는 미구현 — 현재는 전부 `수동`) |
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
| `google_sub` | `varchar(64)` NOT NULL, UNIQUE | |
| `email` | `varchar(255)` NOT NULL | |
| `name` | `varchar(100)` | |
| `role` | `varchar(10)` NOT NULL, default `'user'` | CHECK `IN ('user','admin')`. `ADMIN_EMAILS` 목록에 있으면 최초 로그인 시 `admin`으로 생성 |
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
| `preferred_dong` | `varchar(20)`, nullable | 공시가격 조회용 선호 동 (`c3f7a1d4e9b2`에서 추가) |
| `preferred_ho` | `varchar(20)`, nullable | 공시가격 조회용 선호 호 (`c3f7a1d4e9b2`에서 추가) |

---

## `admin_notification_settings`

관리자 알림 설정 (관리자 1인당 1행).

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `admin_user_id` | `bigint` FK → `users.id`, PK | |
| `failure` | `boolean` NOT NULL, default `true` | |
| `complete` | `boolean` NOT NULL, default `true` | |
| `weekly` | `boolean` NOT NULL, default `false` | |

---

## 만들지 않은 것

사전 분석(`IMPLEMENTATION_PLAN.md` 5번 섹션)에서 제안했던 `dataset_settings`(데이터셋별 자동 수집 토글/주기 저장용)는 실제 스케줄러를 붙이지 않기로 해서 만들지 않았다. "데이터 수집" 화면에서 수동으로 `call`→`apply`를 실행하는 것이 현재 유일한 수집 경로다.
