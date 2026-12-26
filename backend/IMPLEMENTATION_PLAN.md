# APT Analytics 백엔드 구현 사전 분석

작성 기준: `backend/` 현재 소스, `backend/README.md`에 기록된 실제 외부 API 호출 결과, `frontend/src/data/mock.ts` · `frontend/src/admin/data/adminMock.ts` · `frontend/src/types.ts` · `frontend/src/admin/types.ts`, 그리고 루트 `API_SPEC.md`(사용자 5화면 + 관리자 6화면). **이 문서는 분석/계획 문서이며, 코드·테이블·마이그레이션을 실제로 만들지 않았다.**

실제 외부 API에서 확인되지 않은 필드는 추측하지 않고 "미확인"으로 표시했다. 확인된 필드는 모두 이번 세션에서 실제로 호출해 받은 응답에서 그대로 옮겼다.

---

## 1. 기존 백엔드 구조 및 구현 현황

### 스택
FastAPI + httpx(비동기) + pydantic-settings + python-dotenv. DB 드라이버, ORM, 인증 라이브러리는 아직 `requirements.txt`에 없음.

### 디렉터리
```
backend/
├── app/
│   ├── main.py                 # FastAPI 앱 + 5개 테스트 엔드포인트
│   ├── config.py               # Settings(.env 로드): MOLIT_SERVICE_KEY, VWORLD_API_KEY
│   ├── logging_util.py         # 터미널에 요청/응답을 보기 좋게 찍는 함수 하나
│   └── services/
│       ├── complex_service.py          # AptListService4
│       ├── apartment_sale_service.py   # RTMSDataSvcAptTrade
│       ├── apartment_rent_service.py   # RTMSDataSvcAptRent
│       ├── apartment_info_service.py   # AptBasisInfoServiceV5 (기본/상세 2종)
│       └── official_price_service.py   # VWorld getApartHousingPriceAttr
├── .env / .env.example / .gitignore
└── requirements.txt
```

### 구현된 것
- 5개 테스트 엔드포인트(`/api/test/complexes`, `/sales`, `/rents`, `/apartment-info`, `/official-prices`)가 각자 대응하는 서비스 함수를 호출.
- 각 서비스는 **원본 응답을 그대로 패스스루**한다 — 가공·저장·검증 없이 `{ ok, status_code, content_type, json, raw }`를 반환하고 터미널에 요청 URL·파라미터·HTTP 상태·원본 바디를 출력만 함.
- `data.go.kr` 신규 게이트웨이의 실제 호출 규칙(`{기본 URL}/get{서비스명}` 접미사가 필요하다는 것)을 라이브 호출로 알아내서 고쳐놓은 상태. 매매·전월세·단지목록·기본정보 4종은 **실제 데이터로 정상 동작 확인됨**.
- 브이월드(공시가격)는 키는 유효하나(다른 브이월드 API에서는 인증 통과) 이 특정 API(`getApartHousingPriceAttr`)에서 `INCORRECT_KEY`를 계속 반환 — 브이월드 개발자센터에서 해당 API 활용 신청이 승인되지 않았을 가능성이 가장 높음. **아직 실제 공시가격 데이터를 한 번도 받아본 적이 없음.**

### 없는 것 (전부 새로 구현 필요)
- DB 연결/ORM/마이그레이션 — 전무.
- 인증(Google OAuth, 세션/JWT, 관리자 권한 검증) — 전무.
- 수집 이력 저장 — 지금은 터미널에 출력만 하고 사라짐. `JobHistory`에 해당하는 테이블이 없음.
- 데이터 가공/집계(월별 평균, 중위값, 변동률, 시장 점수 등) — 전무.
- 캐싱, 레이트리밋, 스케줄러(자동 수집) — 전무.
- `API_SPEC.md`가 요구하는 리소스 지향 엔드포인트(`/api/complexes/:id/...` 등) — 지금 엔드포인트는 전부 `/api/test/*`이고 1:1 대응되지 않음. **사실상 이번 작업은 지금 있는 백엔드를 "확장"하는 게 아니라, 기존 5개 서비스 함수를 재사용하면서 그 위에 완전히 새로운 계층(DB, 인증, 라우터)을 쌓는 작업이다.**

---

## 2. 외부 API별 실제 데이터 구조 (확인된 것만)

### 2-1. RTMSDataSvcAptTrade (매매 실거래가) — XML, 확인 완료
```
response.body.items.item:
  aptDong, aptNm, buildYear, buyerGbn, cdealDay, cdealType, dealAmount,
  dealDay, dealMonth, dealYear, dealingGbn, estateAgentSggNm, excluUseAr,
  floor, jibun, landLeaseholdGbn, rgstDate, sggCd, slerGbn, umdNm
response.body.{numOfRows, pageNo, totalCount}
response.header.{resultCode, resultMsg}
```
`dealAmount`는 `"215,000"`처럼 천단위 콤마가 포함된 **문자열**(만원 단위)로 온다. `kaptCode`(단지 식별자)는 포함되지 않는다 — `aptNm`(이름 문자열) + `sggCd`+`umdNm`+`jibun`으로만 식별 가능.

### 2-2. RTMSDataSvcAptRent (전월세 실거래가) — XML, 확인 완료
```
response.body.items.item:
  aptNm, aptSeq, buildYear, contractTerm, contractType, dealDay, dealMonth,
  dealYear, deposit, excluUseAr, floor, jibun, monthlyRent, preDeposit,
  preMonthlyRent, roadnm, roadnmbcd, roadnmbonbun, roadnmbubun, roadnmcd,
  roadnmseq, roadnmsggcd, sggCd, umdNm, useRRRight
```
`aptSeq`(예: `"11680-422"`)가 매매 API에는 없는 단지 식별자 역할을 한다는 점이 특이함 — 매매·전월세를 같은 단지로 조인하려면 `aptNm`+`umdNm`+`jibun` 매칭이 필요하고, `aptSeq` 체계가 `kaptCode`와도 다르다(별도 코드 체계). **3개 API의 단지 식별자가 서로 다르다는 것이 가장 큰 데이터 설계 리스크.**

### 2-3. AptBasisInfoServiceV5 — JSON, 확인 완료
기본 정보조회(`getAphusBassInfoV5`):
```
response.body.item:
  kaptCode, kaptName, kaptAddr, codeSaleNm, codeHeatNm, kaptTarea, kaptDongCnt,
  kaptdaCnt, kaptBcompany, kaptAcompany, kaptTel, kaptUrl, codeAptNm, doroJuso,
  codeMgrNm, codeHallNm, kaptUsedate, kaptFax, hoCnt, kaptMarea, kaptMparea60,
  kaptMparea85, kaptMparea135, kaptMparea136, privArea, bjdCode, kaptTopFloor,
  ktownFlrNo, kaptBaseFloor, kaptdEcntp, zipcode
response.header.{resultCode, resultMsg}
```
상세 정보조회(`getAphusDtlInfoV5`, 키 파라미터명이 `ServiceKey`로 대문자인 게 다름):
```
response.body.item:
  kaptCode, kaptName, codeMgr, kaptMgrCnt, kaptCcompany, codeSec, kaptdScnt,
  kaptdSecCom, codeClean, kaptdClcnt, codeGarbage, codeDisinf, kaptdDcnt,
  disposalType, codeStr, kaptdEcapa, codeEcon, codeEmgr, codeFalarm,
  codeWsupply, codeElev, kaptdEcnt, kaptdPcnt, kaptdPcntu, codeNet, kaptdCccnt,
  welfareFacility, kaptdWtimebus, subwayLine, subwayStation, kaptdWtimesub,
  convenientFacility, educationFacility, groundElChargerCnt,
  undergroundElChargerCnt, useYn
```
중요: `kaptMparea60/85/135/136`은 **"60㎡ 이하/초과 85㎡ 이하/..." 구간별 세대수**이지, 프론트 목데이터의 "59㎡/74㎡/84㎡/114㎡" 같은 전용면적 리스트가 아니다. 이 API만으로는 "관심 전용면적" 선택지를 만들 수 없다(4번 항목에서 다시 다룸).

### 2-4. AptListService4 (`getSigunguAptList4`) — JSON, 확인 완료
```
response.body.items[]: kaptCode, kaptName, bjdCode, as1, as2, as3, as4
response.body.{numOfRows, pageNo, totalCount}
```
시군구 코드로만 조회 가능. **이름으로 검색하는 파라미터가 없다** — "아파트 검색" 기능은 이 API를 매 글자 입력마다 호출하는 방식으로는 구현할 수 없고, 사전에 수집된 DB에서 `LIKE` 검색해야 한다.

### 2-5. 브이월드 공동주택가격 속성정보 (`getApartHousingPriceAttr`) — **(갱신) 확인 완료**
당초 두 번 다른 에러/빈 응답(`apartHousingPrices` 래퍼의 `INCORRECT_KEY`, `response` 래퍼의 빈 결과)만 받아 스키마를 확정 못 했었는데, 원인은 `domain` 파라미터 누락이었다. 요청에 `key`/`pnu` 외에 `domain`(키 신청 시 등록한 사이트 URL, `VWORLD_DOMAIN`)·`format=json`·`numOfRows`·`pageNo`를 같이 보내야 하고, 선택 파라미터로 `dongNm`·`hoNm`·`stdrYear`를 받는다. 이 조합으로 실제 데이터를 받아 확정한 응답 스키마:
```
response.apartHousingPrices.field[]:
  pnu, ldCode, aphusNm, dongNm, hoNm, floorNm, prvuseAr, stdrYear, pblntfPc
response.apartHousingPrices.{totalCount, pageNo, numOfRows, resultCode(빈 문자열 = 성공)}
```
`pblntfPc`(공시가격)는 **원 단위** 숫자로 온다(시스템 전체 관례인 만원 단위로 저장 시 변환 필요).

**(이동, backend/README.md에서) 조사 경위**: 처음에는 `getApartHousingPriceAttr`만 `INCORRECT_KEY`를 반환했다. 같은 키로 브이월드 검색(search) API를 호출하면 인증은 통과하고 다른 파라미터 오류만 남아서, 키 자체는 유효하다는 것까지는 확인했었다. 원인은 브이월드가 제공하는 공식 샘플 코드(활용신청 상세 > 기능 테스트 버튼)를 확인해보니 `key` 외에 `domain`(키 신청 시 등록한 사이트 URL)이 필수 파라미터였던 것 — 우리 코드는 `key`/`pnu`만 보내고 `domain`/`format`/`numOfRows`/`pageNo`를 전혀 보내지 않아서 생긴 문제였다. `VWORLD_DOMAIN` 환경변수를 추가하고 `app/services/official_price_service.py`에서 이 값들을 같이 보내도록 고쳐서 해결했다(`tests/test_real_apis.py::test_vworld_official_price_against_real_api`로 확인).

---

## 3. 프론트엔드 API 명세(`API_SPEC.md`) 검토 — 엔드포인트별 분류

분류 기준: **① 외부 API로 직접 구현 가능 / ② DB 가공·집계 필요 / ③ 별도 비즈니스 로직 필요 / ④ 현재 데이터로 불가능 / ⑤ 추가 설계·확인 필요**

| 섹션 | 엔드포인트 | 분류 | 비고 |
|---|---|---|---|
| 0 인증 | `POST /api/auth/google` | ③ | Google OAuth 코드 교환 + 세션 발급. 외부 API/DB 집계가 아니라 표준 OAuth 플로우 구현 |
| 0 인증 | `GET /api/auth/me`, `POST /api/auth/logout` | ② | 세션/유저 테이블 조회 |
| 1 공통 | `GET /api/complexes/favorites` | ② | `users`×`complexes` 조인 (관심 단지 자체는 DB) |
| 1 공통 | `GET /api/complexes/search` | ⑤ | AptListService4엔 이름 검색이 없음 → 사전 수집된 `complexes` 테이블에서 `ILIKE` 검색으로 설계 변경 필요 |
| 1 공통 | `POST /api/complexes/favorites`, `PATCH /api/session/active-complex` | ② | 단순 CRUD |
| 1 공통 | `GET /api/complexes/:id` (name/address/households/builtYear) | ① | AptBasisInfoServiceV5 그대로 매핑 가능 |
| 1 공통 | `GET /api/complexes/:id`의 **`areas`(전용면적 선택지)** | ④→⑤ | 2-3에서 설명한 대로 공식 API에 없는 값. 실거래 데이터에서 관측된 `excluUseAr`를 버킷팅하는 규칙을 먼저 설계해야 함 |
| 2 대시보드 | `summary` (최근 매매/전세/월세 1건) | ② | 최신 거래 1건 쿼리 |
| 2 대시보드 | `summary`의 **`changePct`** | ⑤ | "전월 대비/전년 대비/직전 거래 대비" 중 무엇인지 명세에 정의 안 됨 |
| 2 대시보드 | `price-history` (매매/전세 월별 평균) | ② | GROUP BY 월, AVG(dealAmount) |
| 2 대시보드 | `price-history`의 **월세 `monthlyConverted`** | ④→⑤ | 보증금+월세를 "환산가"로 합치는 전월세 전환율 공식이 정의되어 있지 않음(고정 비율? 한국부동산원 고시 전환율 연동?) |
| 2 대시보드 | `volume` | ② | GROUP BY 월, COUNT(*) |
| 2 대시보드 | `official-value` | ④ | 브이월드 미해결로 전면 블록 |
| 2 대시보드 | `market-signal` (점수 68/100 등) | ④ | **mock 전용 수치.** "시장 점수"를 무엇으로 계산할지 알고리즘 자체가 존재하지 않음 — 기획 확정 전엔 구현 불가 |
| 2 대시보드 | `transactions` (목록) | ① + ② | 원본 필드 그대로 + 페이지네이션/정렬 |
| 3 실거래가 | `transactions/metrics` (평균/중위/최고가/거래량) | ② | PostgreSQL `AVG`, `PERCENTILE_CONT(0.5)`, `MAX`, `COUNT` |
| 3 실거래가 | `transactions/monthly-trend` | ② | 2 대시보드 price-history와 동일 쿼리 재사용 |
| 3 실거래가 | `sort=area_desc` 등 | ② | 단순 정렬 |
| 4 공시가격 | 전체(`detail`, `history`, dong/ho/area 옵션) | ④ | **브이월드 응답을 한 번도 못 받아서 섹션 전체가 막혀 있음.** 키 활성화 전엔 이 섹션 설계 자체를 확정할 수 없음 |
| 5 통합 분석 | `summary`(매매가/전세가/전세가율/월세) | ② | 2번 섹션 값 조합 + 전세가율(전세가÷매매가) 계산 |
| 5 통합 분석 | `rentDetail`(평균 보증금/월세, 변동률) | ② + ⑤ | 집계는 가능하나 변동률 기준은 5번 항목과 동일 이슈 |
| 5 통합 분석 | `officialValueSeparate` | ④ | 브이월드 의존 |
| 6 관리자 | `summary`(누적 건수+API 상태) | ② | `COUNT(*)` + 최근 `collection_jobs` 상태 |
| 6 관리자 | `freshness` | ② | 테이블별 `MAX(collected_at)` 등 |
| 6 관리자 | `system-health`의 PostgreSQL/스케줄러 상태 | ③ | DB 커넥션 풀 라이브러리·스케줄러 라이브러리에서 실시간 조회하는 모니터링 로직 필요 |
| 6 관리자 | `system-health`의 **30일 가동률 바** | ④→⑤ | uptime을 기록하는 체계가 없음 — 별도 헬스체크 로그/테이블 설계부터 필요 |
| 6 관리자 | `datasets` (저장건수/범위/마지막 수집) | ② | 집계 |
| 6 관리자 | `datasets`의 자동수집 토글/주기 | ③ | 설정 저장 + 실제 스케줄러(cron/셀러리/APScheduler) 연동 |
| 6 관리자 | `datasets/:kind/run-now` | ③ | 즉시 실행 잡 큐잉 |
| 6 관리자 | `collect/:kind/call` (매매/전월세) | **①** | 지금 있는 `apartment_sale_service` / `apartment_rent_service`를 거의 그대로 재사용 가능 — **이미 절반 구현되어 있음** |
| 6 관리자 | `collect/:kind/call` (공시가격) | ④ | 브이월드 미해결 |
| 6 관리자 | `collect/:kind/apply` | ③ | upsert(중복 제외/갱신) 로직 — 식별자 매칭 문제(2-2 참고) 포함 |
| 6 관리자 | `jobs`(수집 이력), `jobs/:id`, `/retry` | ② + ③ | `collection_jobs` 테이블 기반 집계 + 재시도 로직 |
| 6 관리자 | `external-apis` 카드/지표 | ② | `collection_jobs` 로그에서 집계 가능 |
| 6 관리자 | `external-apis`의 **`quotaUsedPct`(일일 한도 사용률)** | ④→⑤ | 공공데이터포털/브이월드가 API로 잔여 한도를 제공하는지 확인된 바 없음 — 자체 카운팅으로 대체하거나 포기해야 함 |
| 6 관리자 | `external-apis/:kind/test` | ① | 가벼운 파라미터로 서비스 함수 1회 호출 |
| 6 관리자 | `profile`, `notification-settings` | ② | 단순 테이블 |

### mock에만 존재 vs 실제 계산 가능 — 요약
- **실제 데이터로 계산 가능**: 매매/전세 요약·추이·거래량·통계(평균/중위/최고가/거래량), 단지 기본정보, 수집 이력/API 호출 지표, 관심 단지 CRUD.
- **mock 전용(실데이터로 치환 불가, 기획 재정의 필요)**: 시장 인사이트 점수(68/100), 30일 가동률 바, 전용면적 선택지(59/74/84/114㎡), 월세 환산가(monthlyConverted), 모든 화면의 `changePct` 계산 기준, API 일일 한도 사용률.
- **외부 의존이라 지금은 계산 자체가 불가능**: 공시가격 전 영역(VWorld 키 활성화 대기).

---

## 4. 구현 불가능·추가 검토 필요 항목 (종합)

1. **공시가격(VWorld) 전체** — 키 활성화 확인이 선행되어야 함. 응답 스키마가 두 번 다르게 와서 신뢰 불가 상태이므로, 활성화 후 반드시 실응답으로 스키마를 재확정할 것.
2. **시장 인사이트 점수** — 산정 알고리즘 미정의. 구현하려면 먼저 "무엇을 몇 % 가중치로 합산할지"에 대한 별도 기획이 필요하다.
3. **월세 환산가(monthlyConverted)** — 전월세 전환율 출처 미정(고정값 vs 한국부동산원 고시 전환율 연동).
4. **모든 `changePct`의 비교 기준** — 전월/전년/직전거래 중 하나로 전 화면에 걸쳐 통일 필요.
5. **"관심 전용면적" 프리셋(59/74/84/114㎡)** — 실거래 `excluUseAr`(예: 84.97)를 어떤 규칙으로 버킷에 매핑할지 설계 필요.
6. **단지 식별자 불일치** — 매매(식별자 없음, 이름 매칭) / 전월세(`aptSeq`) / 기본정보·단지목록(`kaptCode`) 세 체계가 서로 다름. 수집 파이프라인에서 이 셋을 어떻게 매칭·병합할지가 전체 설계에서 가장 중요한 미해결 지점이다.
7. **아파트 이름 검색** — 외부 API에 자유 텍스트 검색이 없어 사전 수집 DB 의존적으로 설계 변경.
8. **시스템 가동률/모니터링** — 별도 헬스체크 기록 체계 없이는 30일 가동률을 보여줄 수 없음.
9. **API 일일 호출 한도 사용률** — 외부 API가 한도 조회 기능을 제공하는지 미확인.

---

## 5. PostgreSQL 테이블 설계 초안

원칙: 단순 구조 유지, Repository/UnitOfWork 같은 중간 계층 없이 라우터 → 쿼리 함수 → DB. 공시가격 관련 테이블은 실제 응답을 한 번도 못 받았으므로 컬럼을 확정하지 않고 `raw_response jsonb` 중심으로 최소만 잡는다.

```sql
-- 단지 마스터. AptBasisInfoServiceV5 + AptListService4 수집 결과로 채움 (① 확인된 필드만 사용)
CREATE TABLE complexes (
  kapt_code        text PRIMARY KEY,         -- 공식 API의 kaptCode
  name             text NOT NULL,            -- kaptName
  sigungu_code     text,                     -- bjdCode 앞 5자리
  bjd_code         text,                     -- bjdCode
  address          text,                     -- kaptAddr
  road_address     text,                     -- doroJuso
  households       integer,                  -- kaptdaCnt
  built_date       date,                     -- kaptUsedate (YYYYMMDD 파싱)
  raw_basic        jsonb,                    -- getAphusBassInfoV5 원본
  raw_detail       jsonb,                    -- getAphusDtlInfoV5 원본 (수집했다면)
  collected_at     timestamptz,
  updated_at       timestamptz NOT NULL DEFAULT now()
);

-- 매매 실거래 (RTMSDataSvcAptTrade 원본 필드 그대로, ①)
-- 참고: 공식 API가 kaptCode를 주지 않으므로 complex_id는 이름/법정동/지번 매칭 결과이며 NULL 허용.
CREATE TABLE sale_transactions (
  id               bigserial PRIMARY KEY,
  complex_id       text REFERENCES complexes(kapt_code),
  apt_nm           text NOT NULL,
  sgg_cd           text NOT NULL,
  umd_nm           text,
  jibun            text,
  build_year       integer,
  exclu_use_ar     numeric(7,2),
  floor            integer,
  deal_year        smallint,
  deal_month       smallint,
  deal_day         smallint,
  deal_amount      integer NOT NULL,         -- 만원 단위 정수로 파싱 (원본은 "172,500" 문자열)
  dealing_gbn      text,
  cdeal_type       text,
  cdeal_day        text,
  raw_response     jsonb NOT NULL,
  source_job_id    bigint REFERENCES collection_jobs(id),
  collected_at     timestamptz NOT NULL DEFAULT now(),
  UNIQUE (sgg_cd, umd_nm, jibun, apt_nm, floor, deal_year, deal_month, deal_day, deal_amount)
);

-- 전월세 실거래 (RTMSDataSvcAptRent, ①)
CREATE TABLE rent_transactions (
  id               bigserial PRIMARY KEY,
  complex_id       text REFERENCES complexes(kapt_code),
  apt_seq          text,                     -- 전월세 API 고유 aptSeq (매매와 다른 체계)
  apt_nm           text NOT NULL,
  sgg_cd           text NOT NULL,
  umd_nm           text,
  jibun            text,
  build_year       integer,
  exclu_use_ar     numeric(7,2),
  floor            integer,
  deal_year        smallint,
  deal_month       smallint,
  deal_day         smallint,
  deposit          integer NOT NULL,         -- 만원
  monthly_rent     integer NOT NULL,         -- 만원, 전세면 0
  contract_type    text,
  contract_term    text,
  raw_response     jsonb NOT NULL,
  source_job_id    bigint REFERENCES collection_jobs(id),
  collected_at     timestamptz NOT NULL DEFAULT now(),
  UNIQUE (apt_seq, floor, deal_year, deal_month, deal_day, deposit, monthly_rent)
);

-- 공시가격: 실제 응답 스키마 미확인이므로 컬럼 최소화, raw 중심.
-- ⚠ 브이월드 API 정상 응답을 받은 뒤 실제 필드명으로 컬럼을 추가/확정할 것. 지금은 추측 금지.
CREATE TABLE official_prices (
  id               bigserial PRIMARY KEY,
  complex_id       text REFERENCES complexes(kapt_code),
  pnu              text NOT NULL,
  dong_nm          text,
  ho_nm            text,
  std_year         smallint,
  raw_response     jsonb NOT NULL,          -- 필드 확정 전까지는 전부 여기 보관
  source_job_id    bigint REFERENCES collection_jobs(id),
  collected_at     timestamptz NOT NULL DEFAULT now()
);

-- 수집 작업 이력 — 관리자 "데이터 수집"/"수집 이력"/"API 관리" 3개 화면의 공통 기반
CREATE TABLE collection_jobs (
  id               bigserial PRIMARY KEY,
  kind             text NOT NULL CHECK (kind IN ('sale', 'rent', 'official')),
  method           text NOT NULL CHECK (method IN ('자동', '수동')),
  state            text NOT NULL CHECK (state IN ('running', 'success', 'failed', 'warning')),
  request_params   jsonb NOT NULL,
  http_status      integer,
  requested_count  integer,
  added_count      integer,
  updated_count    integer,
  failed_count     integer,
  error_title      text,
  error_detail     text,
  raw_response     jsonb,
  requested_at     timestamptz NOT NULL,
  responded_at     timestamptz,
  duration_ms      integer
);

-- 데이터셋별 자동 수집 설정 (데이터 현황 화면)
CREATE TABLE dataset_settings (
  kind                   text PRIMARY KEY CHECK (kind IN ('sale', 'rent', 'official')),
  auto_collect_enabled   boolean NOT NULL DEFAULT false,
  schedule_cron          text,              -- 예: "0 21 * * *"
  updated_at             timestamptz NOT NULL DEFAULT now()
);

-- 사용자 (Google OAuth)
CREATE TABLE users (
  id                    bigserial PRIMARY KEY,
  google_sub            text UNIQUE NOT NULL,
  email                 text NOT NULL,
  name                  text,
  role                  text NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin')),
  last_active_complex   text REFERENCES complexes(kapt_code),
  created_at            timestamptz NOT NULL DEFAULT now()
);

-- 관심 단지
CREATE TABLE user_favorite_complexes (
  user_id      bigint REFERENCES users(id) ON DELETE CASCADE,
  complex_id   text REFERENCES complexes(kapt_code),
  created_at   timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, complex_id)
);

-- 관리자 알림 설정
CREATE TABLE admin_notification_settings (
  admin_user_id   bigint PRIMARY KEY REFERENCES users(id),
  failure         boolean NOT NULL DEFAULT true,
  complete        boolean NOT NULL DEFAULT true,
  weekly          boolean NOT NULL DEFAULT false
);
```

설계 메모:
- **중복 수집 대응**: `sale_transactions`/`rent_transactions`에 자연키 `UNIQUE` 제약을 걸어 재수집 시 `ON CONFLICT DO UPDATE`(갱신) / `DO NOTHING`(중복 제외)로 "처리 정책" 옵션을 그대로 구현한다. 공식 API가 거래별 고유 ID를 주지 않으므로 이 복합 유니크 키가 유일한 중복 판별 수단이다.
- **API 호출 이력을 별도 테이블로 쪼개지 않음**: `external-apis` 화면이 필요로 하는 호출 횟수/평균 응답시간/성공률은 전부 `collection_jobs`에서 `GROUP BY kind`로 집계 가능하므로, 불필요한 계층을 늘리지 말라는 요청에 따라 별도 로그 테이블을 만들지 않았다.
- **단지 매칭은 후처리 배치로 분리 권장**: 수집 시점에 매매/전월세 원본을 먼저 그대로 적재하고, `complex_id` 매칭(이름+법정동+지번 유사도)은 별도 배치/트리거로 채우는 2단계 구조를 제안한다 — 수집 자체가 매칭 실패로 막히지 않도록.

---

## 6. 백엔드 디렉터리 구조 제안

```
backend/
├── app/
│   ├── main.py                  # 라우터 등록만 담당
│   ├── config.py                # 기존 + DATABASE_URL, JWT_SECRET, GOOGLE_CLIENT_ID 등 추가
│   ├── logging_util.py          # 유지
│   ├── db/
│   │   ├── session.py           # 엔진/세션 팩토리 — DB 교체 시 이 파일만 바꾸면 되도록 격리
│   │   └── models.py            # SQLAlchemy 모델 (5번 섹션 DDL과 1:1)
│   ├── auth/
│   │   ├── google.py            # 코드 교환, 사용자 upsert
│   │   └── deps.py              # get_current_user / require_admin (FastAPI Depends)
│   ├── services/                # 기존 5개 파일 그대로 유지 (외부 API 호출 책임)
│   │   ├── complex_service.py
│   │   ├── apartment_sale_service.py
│   │   ├── apartment_rent_service.py
│   │   ├── apartment_info_service.py
│   │   └── official_price_service.py
│   ├── collection/              # 신규 — "호출→검증→반영" 파이프라인 (관리자 데이터 수집 전용)
│   │   ├── pipeline.py          # call()/apply() — services/*를 호출해 collection_jobs에 기록
│   │   └── matching.py          # 단지 식별자 매칭 로직 (6번 항목)
│   └── routers/                 # 신규 — API_SPEC.md 엔드포인트
│       ├── auth.py
│       ├── complexes.py         # 1번 섹션
│       ├── dashboard.py         # 2번 섹션
│       ├── transactions.py      # 3번 섹션
│       ├── official_value.py    # 4번 섹션 (VWorld 해결 후)
│       ├── integrated.py        # 5번 섹션
│       └── admin.py             # 6번 섹션
├── requirements.txt              # + sqlalchemy, asyncpg, alembic, python-jose(or authlib), passlib 불필요(OAuth만 사용)
└── alembic/                       # 마이그레이션 (신규)
```

`repositories/`, `use_cases/` 같은 추가 계층은 의도적으로 넣지 않았다 — 쿼리 함수는 각 라우터 파일 또는 `db/models.py` 옆에 직접 두고, DB 교체 지점은 `db/session.py` 하나로 충분히 격리된다.

---

## 7. 단계별 구현 순서

1. **DB 기반 마련**: `db/session.py`(SQLAlchemy async engine) + Alembic 초기 마이그레이션으로 5번 섹션 테이블 생성.
2. **수집 파이프라인 전환**: 기존 `/api/test/*`를 걷어내고, `app/collection/pipeline.py`가 `services/*`를 호출해 `collection_jobs`에 기록하도록 전환. 이 시점에 매매/전월세는 바로 실데이터 적재 가능.
3. **관리자 라우터 1차**: `GET /api/admin/jobs`, `/jobs/:id`, `POST /collect/:kind/call|apply` — ①·② 분류 항목부터. 이 단계까지 하면 "데이터 수집"·"수집 이력" 화면이 실데이터로 동작한다.
4. **인증**: Google OAuth 코드 교환 + `users`/세션 + `require_admin` 의존성. 사용자 라우터보다 먼저 두는 이유는 이후 모든 라우터가 이를 전제하기 때문.
5. **사용자 화면 라우터**: `complexes`, `dashboard`(시장 인사이트 제외), `transactions` — 전부 ①·②로 분류된 것만 우선 구현.
6. **관리자 나머지**: `summary`, `freshness`, `datasets`(스케줄 저장까지만, 실제 스케줄러 연동은 선택), `external-apis`, `settings`.
7. **단지 매칭 배치**: `app/collection/matching.py` — 수집된 원본에서 `complex_id`를 채워 넣는 별도 배치. 이게 끝나야 "단지별" 집계(대시보드 summary 등)가 정확해진다.
8. **보류 항목 재논의 후 구현**: 시장 인사이트 점수, 월세 환산가, `changePct` 기준, 전용면적 버킷 규칙 — 전부 기획 확정이 선행 조건.
9. **브이월드 활성화 확인 후**: 공시가격 전체(4번 섹션 + 대시보드의 공시가격 카드) — 실응답을 받는 즉시 5번 섹션의 `official_prices` 컬럼을 확정하고 진행.

---

## 8. 프론트엔드-백엔드 데이터 계약

- **금액**: 사용자 요청대로 응답에는 `value`(숫자, 만원 단위)만 내려주고 `display` 포맷 문자열은 보내지 않는 방향으로 `API_SPEC.md`를 조정 권장(현재 문서의 예시 JSON에는 둘 다 들어있어, 실제 구현 시 `display` 필드는 제거). 프론트는 이미 `src/data/mock.ts`에서 포맷된 문자열을 직접 쓰고 있으므로, 숫자만 오는 것으로 전환하려면 `formatPrice` 유틸을 프론트에 새로 두어야 함(현재는 없음 — 전부 mock에 완성 문자열로 박혀 있음).
- **에러 포맷**: FastAPI 기본 `{"detail": "..."}` 그대로 쓰되, 공공데이터 API 쪽 오류(resultCode 등)를 그대로 흘려보내지 않고 `{"code": "UPSTREAM_API_ERROR", "message": "..."}` 같은 내부 코드로 한 번 감싸는 것을 권장 — `backend/README.md`에 정리된 `NO_OPENAPI_SERVICE_ERROR` 같은 원문 코드를 프론트가 그대로 받으면 안 됨.
- **페이지네이션**: `API_SPEC.md`가 거래 목록엔 `cursor`, 관리자 이력엔 `kind/state/sort/limit`(오프셋 암묵적)을 섞어 쓰고 있다. 단순화 원칙에 맞춰 둘 다 `page`+`size`로 통일할 것을 권장.
- **정렬/필터 키**: 프론트 `src/components/ui/TransactionTable.tsx`의 정렬 옵션(`최신 계약일`/`거래금액 높은순`/`전용면적순`)은 한글 라벨을 그대로 쓰고 있으므로, API의 `sort` 쿼리값(`latest`/`amount_desc`/`area_desc`)과 한글 라벨 매핑 테이블을 프론트·백엔드 둘 다 동일하게 유지해야 함(현재는 프론트 컴포넌트 내부에만 존재).
- **관리자 권한**: 프론트에는 아직 역할(role) 개념이 없음(`src/auth.tsx`가 단순 불리언). 관리자 라우터를 보호하려면 로그인 응답에 `role`을 내려주고 프론트가 이를 저장하도록 `auth.tsx`도 같이 확장해야 한다 — 이건 지금 범위 밖이지만 8단계에서 막히지 않으려면 미리 인지해둘 것.

---

# 9. 최종 구현 보고

위 1~8번은 구현 **전** 분석이었고, 이 섹션은 실제 구현을 마친 뒤의 결과다. 상세 API 계약은 루트 `API_SPEC.md`, 외부 API 호출 세부사항은 `backend/README.md`를 참고 — 여기서는 요청하신 8개 항목만 간결하게 정리한다.

## 9.1 구현한 API 목록

엔드포인트 전체 목록과 요청/응답 계약은 API_SPEC.md 참고. 여기서는 라우터 구성과 사전 분석(1~8번) 대비 달라진 점만 적는다.

- 라우터 3개: `app/routers/auth.py`, `app/routers/complexes.py`(단지/거래/공시가격, 전부 1~3번 섹션), `app/routers/admin.py`(6번 섹션, 전부 `role=admin` 필요). `app/main.py`의 기존 `/api/test/*` 5개는 손대지 않고 그대로 유지.
- 당초 5번 섹션에서 계획한 단일 `official-prices` 엔드포인트는, 구현 과정에서 DB에 저장하지 않고 브이월드를 그때그때 호출하는 구조로 바뀌면서 `official-price/units`·`/history`·`/preferred-unit` 3개로 쪼갰다(API_SPEC.md 3장).
- `GET /api/complexes/{id}/areas`는 사전 분석에 없던 엔드포인트 — 4번 항목의 "관심 전용면적 프리셋" 문제를, 버킷팅 규칙을 설계하는 대신 "실거래에 관측된 값 그대로 노출"하는 방식으로 우회 해결했다.
- **공시가격(VWorld) 기능**: 처음에는 연결 문제(아래 9.2 참고)로 보류했으나, `domain` 파라미터 누락이 원인임을 찾아 고친 뒤 기능 전체를 구현했다. `official_price`를 다른 4종(sale/rent/complex_list/complex_info)과 동일한 call→apply 파이프라인에 다섯 번째 kind로 추가했고, 매매/전월세와 동일한 "법정동 5자리 + 완전히 같은 이름, 정확히 하나만" 매칭 규칙을 그대로 재사용했다. 실제 호출로 실데이터(서초구 방배동 한 세대의 2014~2022년 공시가격)를 수집·저장하는 것까지 확인했다(9.6 참고). **(갱신) 그 뒤 `official_price`는 collect 파이프라인(`app/collection/pipeline.py`의 `KINDS`)에서 완전히 빠졌다** — 지금은 공시가격을 이 방식으로 수집할 수 없고(`/collect/official_price/call` → `400 INVALID_KIND`), 사용자 화면이 브이월드를 그때그때 직접 호출하는 방식으로만 제공된다(API_SPEC.md 4장 참고). 아래 9.6의 수집 결과는 당시엔 맞았지만 지금은 재현되지 않는 기록이다.

## 9.2 구현하지 않은 API 및 사유

| 미구현 항목 | 사유 |
|---|---|
| 시장 인사이트 점수(`market-signal`) | 점수 산정 알고리즘이 정의된 바 없음 — mock 전용 수치 |
| 월세 환산가(`monthlyConverted`) | 전월세 전환율 출처/공식 미정 |
| 모든 화면의 거래 `changePct`(매매/전세/월세) | 비교 기준(전월/전년/직전거래) 미정 — 공시가격의 `changePct`는 연 1회 산정이라 기준이 명확해서 구현함(위 9.1 참고) |
| 관리자 30일 가동률, API 일일 한도 사용률 | 별도 모니터링 체계 없음 / 외부 API가 한도 조회를 제공하는지 미확인 |
| 자동 수집 스케줄러(`datasets` 토글/주기, `run-now`, `jobs/:id/retry`) | 요청하신 대로 "실제 작동하지 않는 스케줄러를 작동하는 것처럼" 만들지 않기 위해 통째로 제외. 재수집은 수동으로 `call`을 다시 호출하면 된다 |

**(추가) 관심 전용면적 프리셋(59/74/84/114㎡)은 그 뒤 해결했다** — 당초 고민이던 "`excluUseAr`를 구간으로 묶는 규칙"을 아예 설계하지 않고, 대신 `GET /api/complexes/{id}/areas`(9.1 참고)가 그 단지 실거래에 실제로 존재하는 전용면적 값을 그대로 반환하도록 구현했다.

## 9.3 생성한 DB 테이블 (Alembic 리비전 `90499b260aff`, `official_prices` 추가는 `b9106aa56cdb`, `user_favorite_complexes` 컬럼 추가는 `c3f7a1d4e9b2`)

`complexes`, `sale_transactions`, `rent_transactions`, `collection_jobs`, `users`, `user_favorite_complexes`, `admin_notification_settings`, **`official_prices`(추가)** — 총 8개. 사전 분석에서 제안했던 `dataset_settings`(스케줄러 설정)만 위 9.2 사유로 만들지 않았다.

**(갱신) `official_prices`는 그 뒤 리비전 `41139359251a`로 완전히 drop됐다** — 쓰는 코드 경로가 끝까지 없었던 게 확인돼서(`OfficialPrice` 모델, `admin.py`의 관련 통계, 프론트 `official` 필드까지 전부 같이 제거) 테이블째로 정리했다. 현재는 7개 테이블이 남아있다.

**(추가) `user_favorite_complexes` 컬럼 확장**: 공시가격 "선호 동/호" 저장 기능을 위해 `preferred_dong`, `preferred_ho`(둘 다 `varchar(20)`, nullable) 컬럼을 추가했다 — 즐겨찾기한 단지별로 공시가격 조회 시 기본으로 쓸 동/호를 저장하기 위함 (9.1의 `official-price/preferred-unit` 엔드포인트).

## 9.4 마이그레이션 결과

```
alembic upgrade head
INFO [alembic.runtime.migration] Running upgrade  -> 90499b260aff, initial schema
INFO [alembic.runtime.migration] Running upgrade 90499b260aff -> b9106aa56cdb, add official_prices table
INFO [alembic.runtime.migration] Running upgrade b9106aa56cdb -> c3f7a1d4e9b2, add preferred dong/ho to user_favorite_complexes
```
Docker로 띄운 PostgreSQL 16(`apt-analytics-postgres`, 포트 5433)에 실제로 적용해 8개 테이블 생성을 `\dt`로 확인했다. 두 번째 리비전(`official_prices` 추가)은 `collection_jobs.ck_job_kind` CHECK 제약 변경도 같이 포함하는데, 이건 autogenerate가 감지하지 못해 수동으로 추가했다. 세 번째 리비전은 `user_favorite_complexes`에 컬럼 2개만 추가하는 단순 변경이다.

**(갱신)** 네 번째 리비전 `41139359251a`(`drop official_prices table`)가 그 뒤 추가됐다 — `alembic revision --autogenerate`로 생성, `alembic upgrade head`로 적용 확인(`official_prices` drop 외 다른 변경 없음). 지금 `alembic upgrade head` 기준 테이블은 7개다.

## 9.5 테스트 결과

```
pytest                 # 33개, mock/DB(세이브포인트 롤백) 기반, 0.3초
pytest -m real_api     # 7개, 실제 국토교통부/브이월드 API 호출, 2.1초
합계 40개 전부 통과 (함께 실행해도 통과 — 9.6의 실제 운영 데이터와 격리되도록 수정함)
```
- 모킹 테스트와 실제 API 테스트는 파일로 분리(`test_parsing.py`/`test_pipeline.py`/`test_api.py`/`test_google_auth_unit.py` = mock, `test_real_apis.py` = 실제 호출, `pytest.ini`의 `real_api` 마커로 기본 실행에서 제외).
- 검증한 것: XML/JSON 파싱, call이 데이터 테이블을 안 건드리는지, apply가 insert/update를 올바르게 하는지, 재수집 시 중복이 안 생기는지(자연키 UNIQUE + `xmax=0` 트릭으로 insert/update 구분 — Postgres에서 직접 실험해 확인), 단지 매칭 실패(0개/2개 이상) 시 원본은 보존하고 `complex_id`만 NULL로 남는지, 사용자별 관심 단지 격리, 관리자 권한(403/200), 통계 쿼리(AVG/PERCENTILE_CONT/MAX/COUNT) 정확성, Google OAuth 코드 교환 로직(모킹).
- **실제 호출 중 버그 1건 발견·수정**: `AptBasisInfoServiceV5`(JSON)는 숫자를 문자열이 아니라 실제 숫자로 줘서(`kaptdaCnt: 182.0`, XML 기반 매매/전월세 API는 전부 `"182"`처럼 문자열), `app/collection/parsing.py`의 파서가 문자열만 가정하고 있다가 `kind=complex_info`를 실제로 호출했을 때(`tests/test_real_apis.py`) 파싱 에러가 났다. `_parse_int`/`_parse_float`가 문자열·숫자 둘 다 받도록 고쳤다 — mock 테스트만으로는 못 잡았을 버그.
- **테스트 격리 버그 1건 발견·수정**: 실제 서버로 수동 시연(9.6)하면서 개발 DB에 진짜 데이터가 쌓였는데, 그 뒤 전체 테스트를 한 번에 돌리니 일부 테스트가 "DB에 정확히 2행만 있어야 한다"처럼 절대 개수를 가정하다가 깨졌다. 가짜 시군구코드(`99999`)와 조건절 스코핑으로 고쳐서, 이제 개발 DB에 어떤 데이터가 있어도 테스트가 흔들리지 않는다.

## 9.6 실제 외부 API 호출 성공 여부

실제 서버(`uvicorn`)를 띄우고 관리자 토큰으로 직접 호출해 확인:

| 호출 | 결과 |
|---|---|
| `complex_list`(강남구, 50건) → apply | ✅ 50 insert |
| `sale`(강남구 2024.09, 50건) → apply | ✅ 47 insert / 3 update(배치 내 중복 신고 추정), 그중 6건이 이름+법정동 매칭으로 실제 단지에 연결됨 |
| `rent`(동일 지역, 30건) → apply | ✅ 29 insert / 1 update |
| `/api/complexes/{id}/stats`·`/transactions`·`/monthly` | ✅ 위에서 수집한 실데이터로 정확한 값 반환 확인(예: 래미안블레스티지 84.94㎡ 33억) |
| `external-apis/sale/test` (연결 테스트) | ✅ `ok: true`, 200ms |
| 비로그인으로 관리자 API 호출 | ✅ 401 |
| 일반 사용자로 관리자 API 호출 | ✅ 403 |
| `complex_list`(서초구, 200건) → apply | ✅ 200 insert |
| `official_price`(방배동 롯데캐슬아르떼 특정 세대, 2014~2022) → apply | ✅ 8 insert / 2 update(원본 자체에 있던 중복이 자연키로 처리됨). 단지명 표기 차이("롯데캐슬아르떼" vs 등록된 "방배롯데캐슬아르떼")로 실제로는 매칭 안 됨(`complex_id = NULL`) — 매칭 규칙이 설계대로 "불확실하면 연결 안 함"으로 동작. **(갱신) 그 뒤 `official_price`가 파이프라인 `KINDS`에서 빠지면서 이 호출 자체가 더 이상 안 됨** — 위 9.1 참고 |
| `GET /api/complexes/{id}/official-price/units`·`/history`의 그룹핑/전년대비 계산 | ✅ (매칭 실패로 라이브 데모 복잡단지에는 안 걸림 — `tests/test_api.py::test_official_price_units_and_history_are_fetched_live_not_from_db`로 별도 검증) |
| Google 로그인 전체 플로우 | ✅ **(갱신) 해결됨** — `redirect_uri_mismatch`는 `GOOGLE_REDIRECT_URI`와 Google Cloud Console에 등록한 "승인된 리디렉션 URI"가 `localhost`/`127.0.0.1` 표기만 서로 달랐던 것이 원인. 통일한 뒤 정상 동작 |

## 9.7 프론트엔드에서 수정해야 할 사항

**(갱신) 사용자 앱 5개 화면과 관리자 콘솔 전부 이후 작업에서 실제로 연동을 완료했다.** 어느 화면이 어떤 API를 쓰는지, 무엇이 여전히 mock인지는 `API_SPEC.md` 6장 "프론트엔드 연동 현황"이 최신 상태를 담고 있으므로 여기서 다시 적지 않는다. 아래는 그 표에 없는, 구현하면서 생긴 세부 사항만 적는다.
1. 금액 포맷 유틸(`src/utils/format.ts`) 신규 추가 — 원래 프론트가 mock에 포맷된 문자열을 직접 박아 쓰던 것(8번 항목 참고)을 대체.
2. `src/auth.tsx` JWT 저장 + `Authorization` 헤더 연동 완료. `role`은 저장하지만 프론트 라우트 가드는 아직 없음(관리자 화면이 범위 밖이라 불필요).
3. 관심 전용면적 프리셋은 더 이상 mock이 아니지만, `src/data/mock.ts`의 `complex.areas`(옛 59/74/84/114㎡ 프리셋)는 삭제되지 않고 쓰이지 않는 죽은 코드로 남아있다.
4. 관리자 콘솔 연동 과정에서 `adminMock.ts`는 삭제됐다.

## 9.8 실행 및 환경변수 설정 방법

```bash
# 1) PostgreSQL (Docker)
docker run -d --name apt-analytics-postgres \
  -e POSTGRES_USER=apt_analytics -e POSTGRES_PASSWORD=apt_analytics_dev -e POSTGRES_DB=apt_analytics \
  -p 5433:5432 -v apt-analytics-pgdata:/var/lib/postgresql/data postgres:16-alpine
# (다음부터는) docker start apt-analytics-postgres

# 2) 백엔드
cd backend
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --no-access-log   # http://127.0.0.1:8000/docs

# 3) 테스트
pytest                 # 기본: mock/단위
pytest -m real_api     # 실제 외부 API까지
```

`.env` 필수 값(`.env.example` 참고): `MOLIT_SERVICE_KEY`, `VWORLD_API_KEY`, `VWORLD_DOMAIN`(**추가** — 키 신청 시 등록한 도메인/사이트 URL. 이게 빠져서 한동안 `INCORRECT_KEY`가 났었다), `DATABASE_URL`(위 Docker 컨테이너 기준 기본값 들어있음), `JWT_SECRET`(배포 전 교체 필수), `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET`(발급 완료 — 한때 Google Cloud Console의 승인된 리디렉션 URI와 `localhost`/`127.0.0.1` 표기가 달라 `redirect_uri_mismatch`가 났었지만 통일해서 해결함), `FRONTEND_URL`(**추가** — 구글 로그인 성공 후 돌려보낼 프론트 주소, 기본값 `http://localhost:5173`), `ADMIN_EMAILS`(이 목록의 이메일로 로그인하면 자동으로 관리자가 됨).

현재 로컬에 Docker Desktop + `apt-analytics-postgres` 컨테이너와 `uvicorn` 개발 서버(포트 8000)가 떠 있는 상태이며, 9.6의 시연 데이터(강남구 단지 50개·매매 47건·전월세 29건, 서초구 단지 200개, 공시가격 세대 1개의 2014~2022년치)가 실제 개발 DB에 남아있다 — 동작 확인용으로 남겨뒀으니 필요 없으면 지워도 된다.

## 9.9 API 호출 중 알아낸 것 (backend/README.md에서 이동)

**URL 패턴**: data.go.kr 상세페이지의 "호출 주소"는 서비스 기본 URL만 보여주고 실제 오퍼레이션 경로를 생략한다. 실제로는 `{기본 URL}/get{서비스명}` 패턴으로 호출해야 한다 (예: `https://apis.data.go.kr/1613000/RTMSDataSvcAptTrade` + `/getRTMSDataSvcAptTrade`). 이 접미사 없이 호출하면 서비스키 유효 여부와 무관하게 `NO_OPENAPI_SERVICE_ERROR`(reasonCode 12)가 반환된다(서비스키를 아예 빼거나 틀린 값을 넣어도 동일한 에러가 나는 것으로 확인 — 즉 이 에러는 키 문제가 아니라 URL 문제임).

## 9.10 확인하지 못한 것 (낮은 확신도, backend/README.md에서 이동)

- `apartment_info_service.py`의 두 오퍼레이션 경로(`getAphusBassInfoV5`, `getAphusDtlInfoV5`)와 `complex_service.py`의 `getSigunguAptList4`는 실제 호출로 데이터가 정상 반환되는 것까지 확인했지만, 공식 명세 문서 자체를 찾아 대조하지는 못했다. 다른 시/도/법정동/도로명 단위 조회 오퍼레이션(`AptListService4`의 나머지 기능)은 구현하지 않았다.
- `getApartHousingPriceAttr`의 `dongNm`/`hoNm`/`stdrYear`/`domain`은 브이월드 공식 샘플 코드로 필요성은 확인했지만, 각 파라미터의 형식 제약(글자 수, 허용 문자 등)까지는 공식 문서로 확인하지 못했다.

---

## 10. `collect/apply` 응답 지연(11초) 조사 및 수정 (2026-12-26)

### 10.1 증상

관리자 "데이터 수집" 화면에서 수집한 내용을 "반영(apply)"할 때, Cloud Run 운영 환경에서 건수에 비례해 몇 초~11초대까지 걸림(로컬 Docker 환경에서는 재현되지 않음 — 같은 네트워크 안이라 왕복 지연이 거의 없어서 애초에 안 보이는 문제였다).

### 10.2 처음 의심했다가 기각한 가설: DB가 느리다 / 운영 DB(DataScale)를 바꿔야 한다

- Cloud Run(`asia-northeast3`, 서울) → 운영 DB(DataScale, 서울 리전이라고 알려짐)의 `SELECT 1` 왕복을 실측: **~66ms/회** (제 로컬 PC에서 같은 DB로 재면 ~2.8ms — 즉 "DB 자체가 느린 것"이 아니라 Cloud Run↔DataScale 사이 네트워크 경로 문제로 보임).
- 대안으로 Prisma Postgres(임시 테스트 DB, 계정 가입 없이 `npx create-db@latest`로 생성)의 도쿄 리전을 로컬에서 재보니 ~43~60ms/회였으나, **Prisma Postgres는 서울 리전을 제공하지 않는다**(가장 가까운 게 도쿄/싱가포르). Cloud Run 기준으로 실측하지 않은 채 DB를 옮기면 오히려 더 느려질 수 있어 **보류**.
- 결론: DB 왕복 1회 자체는 66ms 정도로 "느리지만 치명적이진 않은" 수준이었고, 진짜 문제는 **같은 job 안에서 이 왕복을 건수만큼 반복**하고 있었던 코드 쪽이었다. DB 교체는 하지 않았다.

### 10.3 진짜 원인: `app/collection/pipeline.py`의 `apply()`가 행(row)마다 DB 왕복을 하나씩 내고 있었음

두 군데에 같은 패턴의 버그가 각각 있었다.

1. **`sale`/`rent` 적용**: 거래가 속한 건물(`apartments`)을 찾거나 새로 만드는 `_resolve_apartment()`가 건물 하나당 `SELECT` 1번(+신규면 `INSERT`/`flush` 1번 추가)을 실행 — 건물 수만큼 왕복이 쌓임.
2. **`complex_list` 적용**: 단지(`complexes`) upsert가 단지 하나당 `INSERT ... ON CONFLICT DO UPDATE ... RETURNING`을 따로 실행 — 단지 수만큼 왕복이 쌓임. (실제로 11초가 걸렸던 job은 이쪽이었다 — 처음엔 거래 건수 133건으로 착각하고 1번 코드부터 고쳤는데, 로그를 다시 보니 `complex_list`였다.)

### 10.4 수정

- 기존 건물/단지는 **IN 조건 배치 조회**로 한 번에 prefetch(`apt_seq` 유무로 두 그룹을 나눠 각 1쿼리).
- 신규 건물/단지는 거래 INSERT와 동일하게 **`pg_insert(...).values(청크).on_conflict_do_nothing/do_update(...).returning(...)`**으로 청크(500건)당 1쿼리로 배치 처리.
- `complex_list`는 같은 `kapt_code`가 페이지 중복 등으로 한 배치 안에 두 번 들어오면 `ON CONFLICT DO UPDATE`가 "같은 행을 두 번 건드림" 에러를 내므로, 배치로 묶기 전에 `kapt_code` 기준으로 먼저 중복을 접는다(나중 값이 이김).
- 커밋: `ab96804`(건물 기존 조회 배치화), `83ed8e4`(건물 신규 생성 배치화), `d0cd21e`(`complex_list` 배치화 — 실제 원인).

### 10.5 검증 결과

같은 지역으로 `complex_list` 수집 → 적용을 Cloud Run 운영 환경에서 재실행: **11266ms → 1249ms**.

### 10.6 남은 일

- `complex_info`(단지 상세) 적용도 건당 `db.get()` 조회를 쓰는 동일 패턴이지만, 보통 한 번에 1건만 수집해서 지금까지 드러나지 않았다 — 아직 배치화하지 않음.
- 조사용으로 `app/routers/admin.py`에 임시로 추가한 `GET /api/admin/debug/db-latency`(DB 왕복 10회 측정) 엔드포인트가 아직 운영에 남아있다 — 정리 예정.
