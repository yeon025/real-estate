# APT Analytics API 명세

실제 구현된 백엔드(`backend/app/`)와 프론트엔드(`frontend/src/`)의 API 계약을 경로/요청/응답 중심으로 정리한 문서입니다. 구현 배경·보류 사유는 `backend/IMPLEMENTATION_PLAN.md` 참고.

## 공통 사항

- Base URL: 백엔드 `http://127.0.0.1:8000` (docker-compose 기준), 프론트는 `VITE_API_BASE_URL`로 지정 (기본값 `http://127.0.0.1:8000`)
- 인증: `Authorization: Bearer <accessToken>` 헤더. `[인증]` 표시된 엔드포인트에 필요.
- 관리자: `[관리자]` 표시된 엔드포인트는 `role=admin`인 사용자만 호출 가능 (아니면 `403 ADMIN_ONLY`)
- 에러 응답: 전부 `{"detail": {"code": "SOME_CODE", "message": "사람이 읽을 설명"}}` 형태
- 금액: 전부 **숫자(만원 단위)**. "17억 2,500만" 같은 표시용 문자열은 서버가 만들지 않고, 프론트의 `src/utils/format.ts`(`formatWon`/`formatArea`/`formatFloor`/`formatDate`)가 포맷함
- 인증 공통 에러: 토큰 없음 `401 NO_TOKEN`, 토큰 무효 `401 INVALID_TOKEN`, 사용자 없음 `401 USER_NOT_FOUND`

---

## 0. 프론트엔드 페이지 경로

라우터는 `HashRouter` — 실제 브라우저 주소는 `http://localhost:5173/#경로` 형태 (예: `/dashboard` → `http://localhost:5173/#/dashboard`). `/login`, `/auth/callback`, 그 외 전부(`*`)를 제외한 모든 경로는 비로그인 상태로 접근하면 `/login`으로 리다이렉트됨 (`RequireAuth`).

| 경로               | 설명                                                                 | 사용 API                                                                                                                                                                                         |
| ------------------ | -------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `/login`           | 구글 로그인 시작 화면                                                | `GET /api/auth/google/login`                                                                                                                                                                     |
| `/auth/callback`   | 구글 로그인 성공 후 `token` 쿼리를 받아 저장하고 `/dashboard`로 이동 | -                                                                                                                                                                                                |
| `/dashboard`       | 관심 단지 요약 카드, 가격 추이, 최근 거래                            | `GET /api/auth/me`, `GET /api/complexes/favorites`, `GET /api/complexes/{complex_id}/transactions`, `GET /api/complexes/{complex_id}/monthly`, `GET /api/complexes/{complex_id}/official-price/units`, `GET /api/complexes/{complex_id}/official-price/history` |
| `/transactions`    | 실거래가 분석 (매매/전세/월세 통계·추이·목록)                        | `GET /api/complexes/{complex_id}/transactions`, `GET /api/complexes/{complex_id}/monthly`, `GET /api/complexes/{complex_id}/stats`, `GET /api/complexes/{complex_id}/areas`                      |
| `/official-value`  | 공시가격 분석 (동/호별 연도 추이)                                    | `GET /api/complexes/{complex_id}/official-price/units`, `GET /api/complexes/{complex_id}/official-price/history`, `GET`/`PUT /api/complexes/{complex_id}/official-price/preferred-unit`          |
| `/integrated`      | 통합 가격 분석 (실거래가 + 공시가격 비교)                            | `GET /api/complexes/{complex_id}/monthly`, `GET /api/complexes/{complex_id}/transactions`, `GET /api/complexes/{complex_id}/areas`, `GET /api/complexes/{complex_id}/official-price/units`, `GET /api/complexes/{complex_id}/official-price/history` |
| `/admin`           | `/admin/dashboard`로 리다이렉트                                      | -                                                                                                                                                                                                |
| `/admin/dashboard` | 관리자 대시보드 (수집 현황 요약)                                     | `GET /api/admin/datasets`, `GET /api/admin/external-apis`, `GET /api/admin/jobs`                                                                                                                 |
| `/admin/status`    | 데이터 현황 (종류별 저장 건수/최신화 시각)                           | `GET /api/admin/datasets`                                                                                                                                                                        |
| `/admin/collect`   | 데이터 수집 실행 UI (call → apply 흐름)                              | `POST /api/admin/collect/{kind}/call`, `POST /api/admin/collect/apply`                                                                                                                           |
| `/admin/history`   | 수집 이력 조회/재시도                                                | `GET /api/admin/jobs`, `GET /api/admin/jobs/{job_id}`, `POST /api/admin/collect/{kind}/call` (재시도)                                                                                            |
| `/admin/api`       | 외부 API 연결 상태/테스트                                            | `GET /api/admin/external-apis`, `POST /api/admin/external-apis/{kind}/test`                                                                                                                      |
| `/admin/settings`  | 관리자 프로필 · 알림 설정                                            | `GET /api/admin/profile`, `GET /api/admin/notification-settings`, `PATCH /api/admin/notification-settings`                                                                                       |
| `*` (그 외 전부)   | `/login`으로 리다이렉트                                              | -                                                                                                                                                                                                |

관리자 라우트는 로그인 여부만 `RequireAuth`로 가드하고 `role=admin` 여부는 프론트에서 따로 검사하지 않음 — 일반 사용자가 관리자 페이지에 들어가도 화면은 열리지만, 그 안에서 호출하는 `/api/admin/*`는 백엔드가 `403 ADMIN_ONLY`로 막아서 데이터가 비어 보임.

---

## 1. 인증 `/api/auth`

---

### `GET /api/auth/google/login`

**프론트 연동**: `getGoogleLoginUrl()` → 로그인 버튼 클릭 시 호출

Query: 없음 · Body: 없음

Response `200`

```json
{
  "authorizationUrl": "https://accounts.google.com/o/oauth2/v2/auth?...",
  "state": "랜덤문자열"
}
```

Response `503` — `GOOGLE_CLIENT_ID` 미설정

```json
{
  "detail": {
    "code": "GOOGLE_OAUTH_NOT_CONFIGURED",
    "message": "사람이 읽을 설명"
  }
}
```

---

### `GET /api/auth/google/callback`

구글이 로그인 후 브라우저를 직접 리다이렉트시키는 경로. 프론트가 직접 호출하지 않음 — 구글 승인 화면 → 이 URL로 자동 이동됨.

Query: `code` (string, 구글이 부여), `state` (string)

Response `307` → 성공 시 `{FRONTEND_URL}/#/auth/callback?token={JWT}`로 리다이렉트, 실패 시 `{FRONTEND_URL}/#/login?error=google_auth_failed`로 리다이렉트 (프론트의 `AuthCallbackPage`가 `token` 쿼리를 받아 저장)

---

### `POST /api/auth/google/callback`

코드 교환 로직 수동 호출/단위 테스트용 (프론트 미사용, GET 버전이 실제 흐름)

Body

```json
{ "code": "..." }
```

Response `200`

```json
{
  "accessToken": "eyJhbGciOi...",
  "user": {
    "id": 1,
    "name": "홍길동",
    "email": "user@example.com",
    "role": "user"
  }
}
```

최초 로그인 시 사용자 자동 생성 (`.env`의 `ADMIN_EMAILS`에 있으면 `role=admin`).

Response `401` — 실패 시

```json
{ "detail": { "code": "GOOGLE_AUTH_FAILED", "message": "사람이 읽을 설명" } }
```

---

### `GET /api/auth/me` `[인증]`

**프론트 연동**: `getMe()` — 로그인 후 사용자 정보 조회

Response `200`

```json
{
  "id": 1,
  "name": "홍길동",
  "email": "user@example.com",
  "role": "user",
  "lastActiveComplex": "A10025675"
}
```

---

## 2. 단지 검색 / 즐겨찾기 / 세션

---

### `GET /api/complexes/search`

**프론트 연동**: `searchComplexes(q, limit)` — 단지 검색 모달

Query: `q` (string, 단지명 부분일치, 생략 시 전체) · `limit` (int, 기본 20)

Response `200`

```json
{
  "items": [
    {
      "id": "A10027875",
      "name": "...",
      "address": "...",
      "roadAddress": "...",
      "households": 500,
      "builtDate": "2015-08-06",
      "sigunguCode": "11680"
    }
  ]
}
```

---

### `GET /api/complexes/{complex_id}`

단지 단건 조회 (프론트 미사용)

Response `200`

```json
{
  "id": "A10027875",
  "name": "...",
  "address": "...",
  "roadAddress": "...",
  "households": 500,
  "builtDate": "2015-08-06",
  "sigunguCode": "11680"
}
```

위 `GET /api/complexes/search`의 `items[]`와 동일한 단지 객체

Response `404`

```json
{ "detail": { "code": "COMPLEX_NOT_FOUND", "message": "사람이 읽을 설명" } }
```

---

### `GET /api/complexes/favorites` `[인증]`

**프론트 연동**: `getFavorites()` — 즐겨찾기 목록/현재 분석 단지

Response `200`

```json
{
  "count": 2,
  "items": [{ "...단지 객체...": "" }],
  "activeComplexId": "A10025675"
}
```

---

### `POST /api/complexes/favorites` `[인증]`

**프론트 연동**: `addFavorite(complexId)` — 검색 모달에서 단지 추가

Body

```json
{ "complexId": "A10025675" }
```

Response `201`

```json
{
  "count": 2,
  "items": [{ "...단지 객체...": "" }],
  "activeComplexId": "A10025675"
}
```

`GET /api/complexes/favorites`와 동일한 스키마(갱신된 목록)

Response `404`

```json
{ "detail": { "code": "COMPLEX_NOT_FOUND", "message": "사람이 읽을 설명" } }
```

---

### `DELETE /api/complexes/favorites/{complex_id}` `[인증]`

**프론트 연동**: `removeFavorite(complexId)`

Path: `complex_id` · Response `204`: 본문 없음

---

### `PATCH /api/session/active-complex` `[인증]`

**프론트 연동**: `setActiveComplex(complexId)` — 사이드바에서 단지 전환 시

Body

```json
{ "complexId": "A10025675" }
```

Response `200`

```json
{ "activeComplexId": "A10025675" }
```

`users.last_active_complex`에 저장되어 이후 `GET /api/auth/me`에도 반영됨.

Response `404`

```json
{ "detail": { "code": "COMPLEX_NOT_FOUND", "message": "사람이 읽을 설명" } }
```

---

## 3. 실거래가 / 통계 / 공시가격

`deal_type`은 `매매` · `전세` · `월세` 중 하나 (`전세`/`월세`는 같은 원본을 월세금액 `0` 여부로 서버가 구분).

---

### `GET /api/complexes/{complex_id}/transactions`

**프론트 연동**: `getTransactions(complexId, dealType, page, size)` — 대시보드 최근 거래, 실거래가 분석 테이블

Path: `complex_id` · Query: `deal_type` (기본 `매매`), `page` (기본 1), `size` (기본 20)

Response `200`

```json
{
  "items": [
    {
      "date": "2024-09-28",
      "type": "매매",
      "area": 59.98,
      "floor": 18,
      "deposit": null,
      "rent": null,
      "amount": 215000
    }
  ],
  "page": 1,
  "size": 20
}
```

`전세`는 `deposit`만, `월세`는 `deposit`+`rent`만, `매매`는 `amount`만 채워짐.

---

### `GET /api/complexes/{complex_id}/stats`

**프론트 연동**: `getStats(complexId, dealType)` — 실거래가 분석 화면의 평균/중위/최고가 카드

Path: `complex_id` · Query: `deal_type` (기본 `매매`)

Response `200`

```json
{
  "dealType": "매매",
  "count": 12,
  "avg": 169750.0,
  "median": 170500.0,
  "max": 172500
}
```

PostgreSQL `AVG`/`PERCENTILE_CONT(0.5)`/`MAX`/`COUNT` 실시간 집계 (캐시 없음).

---

### `GET /api/complexes/{complex_id}/monthly`

**프론트 연동**: `getMonthly(complexId, dealType)` — 가격 추이 차트, 거래량 차트

Path: `complex_id` · Query: `deal_type` (기본 `매매`)

Response `200`

```json
{
  "dealType": "매매",
  "points": [{ "month": "24.09", "avgAmount": 169750.0, "volume": 2 }]
}
```

---

### `GET /api/complexes/{complex_id}/areas`

**프론트 연동**: `getAreas(complexId)` — 실거래가 분석/통합 분석 화면의 전용면적 필터

Path: `complex_id`

Response `200`

```json
{ "areas": [59.98, 74.82, 84.97, 114.83] }
```

이 단지의 매매·전월세 실거래(`sale_transactions`/`rent_transactions`)에 실제로 존재하는 `excluUseAr` 값만 중복 제거·오름차순 정렬해 반환 (소수점 둘째 자리). 공식 API에 "관심 전용면적" 선택지가 따로 없어서, 버킷팅 규칙을 설계하는 대신 실거래에 관측된 값을 그대로 쓰는 방식으로 구현했다.

---

### `GET /api/complexes/{complex_id}/official-price/units`

**프론트 연동**: `getOfficialPriceUnits(complexId)` — 공시가격 분석 화면, 대시보드/통합분석 공시가격 카드 (동/호 선택 드롭다운)

Path: `complex_id`

Response `200`

```json
{
  "year": 2023,
  "units": [{ "dongNm": "109", "hoNm": "1001", "excluUseAr": 147.72 }]
}
```

DB에 저장하지 않고 브이월드 API를 그때그때 호출한다. 데이터가 있는 가장 최근 연도(`year`, 최대 6년 전까지 역순 탐색) 기준으로 동/호 목록만 반환 — 모든 연도를 다 뒤지면 느려서다. 브이월드 호출 실패 시 `502 OFFICIAL_PRICE_API_ERROR`, 단지에 PNU(주소/법정동코드) 정보가 없으면 `422 PNU_UNAVAILABLE`.

---

### `GET /api/complexes/{complex_id}/official-price/history`

**프론트 연동**: `getOfficialPriceHistory(complexId, dong, ho)` — 위 드롭다운에서 동/호를 고른 뒤 연도별 추이

Path: `complex_id` · Query: `dong`(동명), `ho`(호명) — 둘 다 필수

Response `200`

```json
{
  "history": [
    { "year": "2022", "dongNm": "109", "hoNm": "1001", "value": 218800, "changePct": 5.8 }
  ]
}
```

이 역시 DB를 거치지 않고 브이월드를 직접 호출한다. `changePct`는 같은 동/호 안에서만 전년 대비로 계산 (전년도 데이터가 없으면 `null`). 에러 코드는 `official-price/units`와 동일.

---

### `GET`/`PUT /api/complexes/{complex_id}/official-price/preferred-unit` `[인증]`

**프론트 연동**: `getPreferredUnit(complexId)` / `savePreferredUnit(complexId, dong, ho)` — 공시가격 분석 화면에 다시 들어와도 마지막으로 보던 동/호가 자동으로 선택되도록

Path: `complex_id` · `PUT` Body: `{ "dongNm": "109", "hoNm": "1001" }` (둘 다 필수)

Response `200` (GET/PUT 공통)

```json
{ "dongNm": "109", "hoNm": "1001" }
```

즐겨찾기(`user_favorite_complexes`)에 추가한 단지에 한해서만 저장 가능 — 즐겨찾기하지 않은 단지에 `PUT`하면 `404 COMPLEX_NOT_FAVORITED`. `GET`은 저장한 적 없으면 `dongNm`/`hoNm` 둘 다 `null`.

---

## 4. 관리자 — 데이터 수집 `[관리자]`

전부 `/api/admin` 하위, `role=admin` 필요. `/collect/{kind}/call`·`/collect/apply`(실제 수집)가 지원하는 `kind`는 `sale` · `rent` · `complex_list` · `complex_info` 4개뿐이다. `official_price`(공시가격)는 더 이상 이 파이프라인으로 수집하지 않는다 — 사용자 화면이 브이월드를 그때그때 직접 호출하는 방식으로 바뀌었고(3장 공시가격 API 참고), `official_price`는 `POST /api/admin/external-apis/{kind}/test`(연결 테스트)에서만 유효한 값이다. `/collect/official_price/call`을 호출하면 `400 INVALID_KIND`.

> **프론트 연동**: 관리자 콘솔(`frontend/src/admin/`)이 `frontend/src/admin/api/adminApi.ts`를 통해 아래 API를 실제로 호출합니다. 자세한 화면별 매핑은 0장 참고.

---

### `GET /api/admin/datasets`

**프론트 연동**: `getDatasets()` — 관리자 대시보드 요약 카드, 데이터 현황 화면

Response `200`

```json
{
  "sale": {
    "storedCount": 47,
    "rangeFrom": "2024-9",
    "rangeTo": "2024-9",
    "lastCollectedAt": "2026-12-12T19:21:01Z"
  },
  "rent": {
    "storedCount": 29,
    "rangeFrom": "2024-9",
    "rangeTo": "2024-9",
    "lastCollectedAt": "2026-12-12T19:21:41Z"
  },
  "complex": { "storedCount": 50, "lastCollectedAt": "2026-12-12T19:20:56Z" }
}
```

---

### `GET /api/admin/jobs`

**프론트 연동**: `getJobs()` — 관리자 대시보드 최근 이력, 수집 이력 화면

Query: `kind`, `state`, `page` (기본 1), `size` (기본 20) — 전부 선택

Response `200`

```json
{
  "items": [
    {
      "id": 49,
      "kind": "sale",
      "method": "수동",
      "state": "success",
      "httpStatus": 200,
      "requestedCount": 224,
      "addedCount": 47,
      "updatedCount": 3,
      "failedCount": 0,
      "durationMs": 209,
      "requestedAt": "...",
      "respondedAt": "..."
    }
  ]
}
```

---

### `GET /api/admin/jobs/{job_id}`

**프론트 연동**: `getJobDetail(jobId)` — 수집 이력 상세 모달

Path: `job_id`

Response `200`: 위 목록 항목 전체 필드 + `requestParams`, `errorTitle`, `errorDetail`, `rawResponse`(원본 응답 텍스트)

Response `404`

```json
{ "detail": { "code": "JOB_NOT_FOUND", "message": "사람이 읽을 설명" } }
```

---

### `POST /api/admin/collect/{kind}/call`

**프론트 연동**: `collectCall(kind, params)` — 데이터 수집 화면의 "API 호출 및 데이터 검증" 버튼, 수집 이력 상세의 "같은 조건으로 재시도" 버튼

외부 API를 실제 호출해 파싱/검증만 함. **DB는 변경하지 않음.**

Path: `kind` · Body

```json
{
  "params": {
    "lawd_cd": "11680",
    "deal_ymd": "202409",
    "page_no": 1,
    "num_of_rows": 100
  }
}
```

(`kind=complex_list` → `{"sigungu_code": "...", "page_no": 1, "num_of_rows": 100}` · `kind=complex_info` → `{"kapt_code": "A10027875", "detail": false}`. `kind=official_price`는 지원하지 않음 — 위 4장 안내 참고)

Response `200`

```json
{
  "jobId": 49,
  "state": "previewed",
  "httpStatus": 200,
  "requestedCount": 224,
  "previewCount": 50,
  "failedCount": 0,
  "errorTitle": null,
  "errorDetail": null,
  "samplePreview": [{ "apt_nm": "도곡렉슬", "deal_amount": 215000 }]
}
```

`state`: `previewed`(정상, apply 가능) 또는 `failed`.

Response `400` — 잘못된 `kind`

```json
{ "detail": { "code": "INVALID_KIND", "message": "사람이 읽을 설명" } }
```

---

### `POST /api/admin/collect/apply`

**프론트 연동**: `collectApply(jobId)` — 데이터 수집 화면의 "데이터베이스 반영" 확인 모달

`call()`이 만든 job을 실제 DB에 반영 (재호출 없음 — call 시점 파싱 데이터 그대로 사용)

Body

```json
{ "jobId": 49 }
```

Response `200`

```json
{
  "jobId": 49,
  "state": "success",
  "addedCount": 47,
  "updatedCount": 3,
  "failedCount": 0
}
```

Response `409` — `state=previewed`가 아닌 job 재적용

```json
{ "detail": { "code": "APPLY_FAILED", "message": "사람이 읽을 설명" } }
```

**단지 매칭 규칙(매매/전월세/공시가격 공통)**: `(법정동코드 5자리 + 완전히 같은 단지명)`으로 `complexes`에 정확히 하나만 걸릴 때만 연결. 0개/2개 이상이면 `complex_id = NULL`로 원본 그대로 저장 (추측 연결 안 함).

---

### `GET /api/admin/external-apis`

**프론트 연동**: `getExternalApis()` — 관리자 대시보드 API 상태 카드, API 관리 화면

Response `200`

```json
{
  "apis": [
    {
      "kind": "sale",
      "totalCalls": 1,
      "successCalls": 1,
      "failedCalls": 0,
      "avgLatencyMs": 209.0,
      "lastCalledAt": "..."
    }
  ]
}
```

`collection_jobs` 로그 집계 (별도 호출 로그 테이블 없음).

---

### `POST /api/admin/external-apis/{kind}/test`

**프론트 연동**: `testExternalApi(kind)` — API 관리 화면의 "API 연결 테스트" 버튼

가벼운 파라미터로 실제 서비스 함수 1회 호출해 연결 확인 (job 기록 안 남김)

Path: `kind` (`sale`|`rent`|`complex_list`|`complex_info`|`official_price`)

Response `200`

```json
{ "kind": "sale", "ok": true, "httpStatus": 200, "latencyMs": 200 }
```

Response `400` — 알 수 없는 `kind`

```json
{ "detail": { "code": "INVALID_KIND", "message": "사람이 읽을 설명" } }
```

---

### `GET /api/admin/profile`

**프론트 연동**: `getAdminProfile()` — 관리자 헤더의 이름, 관리자 설정 화면의 프로필 카드

Response `200`

```json
{ "id": 1, "name": "...", "email": "...", "role": "admin", "createdAt": "..." }
```

---

### `GET /api/admin/notification-settings`

**프론트 연동**: `getNotificationSettings()` — 관리자 설정 화면의 알림 토글 초기값

Response `200`

```json
{ "failure": true, "complete": true, "weekly": false }
```

최초 조회 시 기본값으로 자동 생성.

---

### `PATCH /api/admin/notification-settings`

**프론트 연동**: `updateNotificationSettings(body)` — 알림 토글 클릭 시 즉시 저장

Body / Response `200`

```json
{ "failure": true, "complete": true, "weekly": false }
```

---

## 5. 외부 공식 API 연동 테스트 패스스루

인증 불필요. 국토교통부/브이월드 **원본 응답을 그대로** 돌려주는 구현 확인용 엔드포인트 — 고정된 응답 스키마 없음(각 공식 API 문서 참고). 프론트는 호출하지 않음.

| 경로                            | 외부 API                                     | 기본 Query                                                        |
| ------------------------------- | -------------------------------------------- | ----------------------------------------------------------------- |
| `GET /`                         | -                                            | 없음 — `{"message": "..."}` 반환                                  |
| `GET /api/test/complexes`       | AptListService4 `getSigunguAptList4`         | `sigungu_code=11680`, `page_no=1`, `num_of_rows=10`               |
| `GET /api/test/sales`           | RTMSDataSvcAptTrade `getRTMSDataSvcAptTrade` | `lawd_cd=11680`, `deal_ymd=202409`, `page_no=1`, `num_of_rows=10` |
| `GET /api/test/rents`           | RTMSDataSvcAptRent `getRTMSDataSvcAptRent`   | `lawd_cd=11680`, `deal_ymd=202409`, `page_no=1`, `num_of_rows=10` |
| `GET /api/test/apartment-info`  | AptBasisInfoServiceV5                        | `kapt_code=A10027875`, `detail=false`                             |
| `GET /api/test/official-prices` | 브이월드 `getApartHousingPriceAttr`          | `pnu`(필수, 19자리), `dong_nm`/`ho_nm`/`std_year`(선택)           |

---

## 6. 프론트엔드 연동 현황

| 화면                                                      | 사용 API                                                                                                                                                                                         | 상태    |
| --------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------- |
| 로그인                                                    | `GET /api/auth/google/login`, `GET /api/auth/google/callback`(리다이렉트)                                                                                                                        | ✅ 연동 |
| 대시보드 / 실거래가 분석 / 공시가격 분석 / 통합 가격 분석 | `GET /api/auth/me`, `GET·POST·DELETE /api/complexes/favorites`, `PATCH /api/session/active-complex`, `GET /api/complexes/search`, `GET /api/complexes/{id}/transactions,monthly,stats,areas`, `GET /api/complexes/{id}/official-price/units,history`, `GET·PUT /api/complexes/{id}/official-price/preferred-unit` | ✅ 연동 |
| 관리자 콘솔(`frontend/src/admin/`)                        | `GET·POST·PATCH /api/admin/*` (4장), `frontend/src/admin/api/adminApi.ts`로 래핑                                                                                                                 | ✅ 연동 |

**의도적으로 여전히 mock인 값**: 시장 인사이트 패널, 실거래가 화면의 `changePct`(공시가격 `changePct`는 실제 계산값), 가격 차트의 월세 환산가(`monthlyConverted`), 통합분석의 "월세 분리 분석" 카드 — 비교/산정 기준이 확정되지 않아 임의로 구현하지 않았습니다. (관심 전용면적 프리셋은 더 이상 mock이 아님 — `GET /api/complexes/{id}/areas`가 실거래에 실제 존재하는 전용면적을 반환하는 것으로 대체됨. `frontend/src/data/mock.ts`의 `complex.areas`는 더 이상 쓰이지 않는 죽은 코드.)

**관리자 콘솔에서 뺀 것(백엔드에 대응 기능이 없어서)**: 자동 수집 스케줄러 토글/주기 설정, "지금 실행"(스케줄 실행), API 일일 한도 사용률(`quotaUsedPct`), 30일 가동률 — 실제 스케줄러나 한도 조회 API가 없어서, 켜져 있는 것처럼 보이는 가짜 UI를 만들지 않고 화면에서 제거했습니다. "데이터 수집" 화면에서 수동으로 `call`→`apply`를 실행하는 것이 현재 유일한 수집 경로입니다.
