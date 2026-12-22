# APT Analytics API 명세

실제 구현된 백엔드(`backend/app/`)와 프론트엔드(`frontend/src/`)의 API 계약을 경로/요청/응답 중심으로 정리한 문서입니다.

## 공통 사항

- Base URL: 백엔드 `http://127.0.0.1:8000` (docker-compose 기준), 프론트는 `VITE_API_BASE_URL`로 지정 (기본값 `http://127.0.0.1:8000`)
- 인증: `Authorization: Bearer <accessToken>` 헤더. `[인증]` 표시된 엔드포인트에 필요.
- `[인증 선택]`: 토큰이 없어도(게스트) 호출할 수 있고, 있으면 그 사용자 기준으로 동작이 달라짐.
- 관리자: `[관리자]` 표시된 엔드포인트는 `role=admin`인 사용자만 호출 가능 (아니면 `403 ADMIN_ONLY`)
- 에러 응답: 전부 `{"detail": {"code": "SOME_CODE", "message": "사람이 읽을 설명"}}` 형태
- 금액: 전부 **숫자(만원 단위)**. "17억 2,500만" 같은 표시용 문자열은 서버가 만들지 않고, 프론트의 `src/utils/format.ts`(`formatWon`/`formatArea`/`formatFloor`/`formatDate`)가 포맷함
- 인증 공통 에러: 토큰 없음 `401 NO_TOKEN`, 토큰 무효 `401 INVALID_TOKEN`, 사용자 없음 `401 USER_NOT_FOUND`

---

## 0. 프론트엔드 페이지 경로

라우터는 `HashRouter` — 실제 브라우저 주소는 `http://localhost:5173/#경로` 형태 (예: `/dashboard` → `http://localhost:5173/#/dashboard`). `/login`, `/auth/callback`, 그 외 전부(`*`)를 제외한 모든 경로는 비로그인 상태로 접근하면 `/login`으로 리다이렉트됨.

| 경로               | 설명                                                                 | 사용 API                                                                                                                                                                                         |
| ------------------ | -------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `/login`           | 구글 로그인 시작 화면 + "게스트로 둘러보기" 버튼                    | `GET /api/auth/google/login`                                                                                                                                                                     |
| `/auth/callback`   | 구글 로그인 성공 후 `token` 쿼리를 받아 저장하고 `/dashboard`로 이동 | -                                                                                                                                                                                                |
| `/dashboard`       | 관심 단지 요약 카드, 가격 추이, 최근 거래                            | `GET /api/auth/me`, `GET /api/complexes/favorites`, `GET /api/complexes/{complex_id}/transactions`, `GET /api/complexes/{complex_id}/monthly`, `GET /api/complexes/{complex_id}/official-price/units`, `GET /api/complexes/{complex_id}/official-price/history` |
| `/transactions`    | 실거래가 분석 (매매/전세/월세 통계·추이·목록)                        | `GET /api/complexes/{complex_id}/transactions`, `GET /api/complexes/{complex_id}/monthly`, `GET /api/complexes/{complex_id}/stats`, `GET /api/complexes/{complex_id}/areas`                      |
| `/official-value`  | 공시가격 분석 (동/호별 연도 추이). 게스트는 선호 동/호 저장 불가(버튼 비활성화) | `GET /api/complexes/{complex_id}/official-price/units`, `GET /api/complexes/{complex_id}/official-price/history`, `GET`/`PUT /api/complexes/{complex_id}/official-price/preferred-unit`          |
| `/ai-analysis`     | 자연어 질문 기반 AI 분석. 게스트도 호출 가능하나 IP당 빈도 제한      | `POST /api/analysis`                                                                                                                                                                             |
| `/admin`           | `/admin/dashboard`로 리다이렉트                                      | -                                                                                                                                                                                                |
| `/admin/dashboard` | 관리자 대시보드 (수집 현황 요약)                                     | `GET /api/admin/datasets`, `GET /api/admin/external-apis`, `GET /api/admin/jobs`                                                                                                                 |
| `/admin/status`    | 데이터 현황 (서울 구별 지도/표, 구 상세 월별 저장 현황)             | `GET /api/admin/coverage/summary`, `GET /api/admin/coverage/{sgg_cd}/months`, `GET /api/admin/jobs` (구 상세의 최근 작업)       |
| `/admin/collect`   | 데이터 수집 실행 UI (call → apply 흐름)                              | `POST /api/admin/collect/{kind}/call`, `POST /api/admin/collect/apply`                                                                                                                           |
| `/admin/history`   | 수집 이력 조회/재시도                                                | `GET /api/admin/jobs`, `GET /api/admin/jobs/{job_id}`, `POST /api/admin/collect/{kind}/call` (재시도)                            |
| `/admin/api`       | 외부 API 연결 상태/테스트                                            | `GET /api/admin/external-apis`, `POST /api/admin/external-apis/{kind}/test`                                                                                                                      |
| `/admin/users`     | 사용자 관리 (가입 사용자 목록·요약, 게스트 호출 추이)                | `GET /api/admin/users/summary`, `GET /api/admin/users`, `GET /api/admin/guests/summary`                                                                                                           |
| `/admin/settings`  | 관리자 프로필 · 알림 설정                                            | `GET /api/admin/profile`, `GET /api/admin/notification-settings`, `PATCH /api/admin/notification-settings`                                                                                       |
| `*` (그 외 전부)   | `/login`으로 리다이렉트                                              | -                                                                                                                                                                                                |

---

## 1. 인증 `/api/auth`

---

### `GET /api/auth/google/login`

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

Response `307` — 성공 시 `{FRONTEND_URL}/#/auth/callback?token={JWT}`로 리다이렉트 (프론트의 `AuthCallbackPage`가 `token` 쿼리를 받아 저장)

Response `307` — 실패 시 `{FRONTEND_URL}/#/login?error=google_auth_failed`로 리다이렉트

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

Response `204`: 본문 없음

---

### `PATCH /api/session/active-complex` `[인증]`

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

Query:

- `deal_type` (기본 `매매`)
- `area` (float, 전용면적 필터, 생략 시 전체)
- `period` (`최근 6개월`|`최근 1년`|`최근 3년`|`최근 5년`|`최근 10년`|`전체`, 기본 `전체`)
- `sort` (`계약일 최신순`|`거래금액 높은순`|`전용면적순`, 기본 `계약일 최신순`)
- `page` (기본 1), `size` (기본 20)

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
  "size": 20,
  "total": 47
}
```

`전세`는 `deposit`만, `월세`는 `deposit`+`rent`만, `매매`는 `amount`만 채워짐. `total`은 `size`로 자르기 전, 필터 적용 후의 전체 건수(페이지네이션용).

---

### `GET /api/complexes/{complex_id}/stats`

Query:

- `deal_type` (기본 `매매`)
- `area` (float, 전용면적 필터, 생략 시 전체)
- `period` (`최근 6개월`|`최근 1년`|`최근 3년`|`최근 5년`|`최근 10년`|`전체`, 기본 `전체`)
- `metric` (`deposit`|`rent`, `deal_type=월세`일 때만 의미 있음 — 보증금/월세 중 어느 쪽을 집계할지)

Response `200`

```json
{
  "dealType": "매매",
  "count": 12,
  "avg": 169750.0,
  "median": 170500.0,
  "max": 172500,
  "min": 150000
}
```

---

### `GET /api/complexes/{complex_id}/monthly`

Query: `deal_type`, `area`, `period`, `metric` — `/stats`와 동일

Response `200`

```json
{
  "dealType": "매매",
  "points": [
    { "month": "24.09", "date": "2024-09-01", "avgAmount": 169750.0, "volume": 2, "max": 172500, "min": 166000 }
  ]
}
```

`period`가 `최근 6개월`이면 월별 대신 **주 단위**로 묶어서 반환한다(점이 너무 적어 보이지 않도록) — 이때 `month`은 `MM.DD`, `date`는 해당 주 시작일.

---

### `GET /api/complexes/{complex_id}/areas`

Response `200`

```json
{ "areas": [59.98, 74.82, 84.97, 114.83] }
```

이 단지의 매매·전월세 실거래(`sale_transactions`/`rent_transactions`)에 실제로 존재하는 `excluUseAr` 값만 중복 제거·오름차순 정렬해 반환 (소수점 둘째 자리).

---

### `GET /api/complexes/{complex_id}/official-price/units`

Response `200`

```json
{
  "year": 2023,
  "units": [{ "dongNm": "109", "hoNm": "1001", "excluUseAr": 147.72 }]
}
```

데이터가 있는 가장 최근 연도(`year`, 최대 6년 전까지 역순 탐색) 기준으로 동/호 목록만 반환. 브이월드 호출 실패 시 `502 OFFICIAL_PRICE_API_ERROR`, 단지에 PNU(주소/법정동코드) 정보가 없으면 `422 PNU_UNAVAILABLE`.

---

### `GET /api/complexes/{complex_id}/official-price/history`

Query: `dong`(동명), `ho`(호명) — 둘 다 필수

Response `200`

```json
{
  "history": [
    { "year": "2022", "dongNm": "109", "hoNm": "1001", "value": 218800, "changePct": 5.8 }
  ]
}
```

`changePct`는 같은 동/호 안에서만 전년 대비로 계산 (전년도 데이터가 없으면 `null`). 에러 코드는 `official-price/units`와 동일.

---

### `GET /api/complexes/{complex_id}/official-price/preferred-unit` `[인증]`

Response `200`

```json
{ "dongNm": "109", "hoNm": "1001" }
```

저장한 적 없으면 `dongNm`/`hoNm` 둘 다 `null`.

---

### `PUT /api/complexes/{complex_id}/official-price/preferred-unit` `[인증]`

Body (둘 다 필수)

```json
{ "dongNm": "109", "hoNm": "1001" }
```

Response `200`

```json
{ "dongNm": "109", "hoNm": "1001" }
```

즐겨찾기(`user_favorite_complexes`)에 추가한 단지에 한해서만 저장 가능.

Response `404` — 즐겨찾기하지 않은 단지에 호출한 경우

```json
{ "detail": { "code": "COMPLEX_NOT_FAVORITED", "message": "사람이 읽을 설명" } }
```

---

## 4. AI 분석

---

### `POST /api/analysis` `[인증 선택]`

자연어 질문 → (LLM이 내부 DB/외부 공시가격 자료 중 필요한 것을 Tool로 조회) → 근거와 출처가 붙은 분석 결과. 질문·답변은 어디에도 저장하지 않는다.

로그인 없이(게스트) 호출할 수 있다 — 이때 IP 해시 기준으로 아래 레이트리밋이 걸린다. 로그인 사용자는 레이트리밋이 없다.

Body

```json
{ "complexId": "A10027875", "question": "2025년에 이 아파트 매매가격이 상승한 이유가 뭐야?" }
```

`question`은 2~500자.

Response `200`

```json
{
  "question": "...",
  "complexId": "A10027875",
  "complexName": "...",
  "summary": "...",
  "detail": "...",
  "confirmedFacts": [{ "text": "...", "sourceIds": ["sale_transactions"] }],
  "possibleCauses": [{ "text": "...", "sourceIds": ["..."] }],
  "unverified": ["..."],
  "clarificationQuestion": null,
  "verdict": "...",
  "report": "...",
  "sources": ["..."],
  "toolsUsed": [{ "name": "...", "args": {}, "status": "ok", "durationMs": 120, "note": null }],
  "meta": {
    "llmCalls": 2,
    "toolCalls": 3,
    "followupCalls": 0,
    "elapsedMs": 4200,
    "warnings": [],
    "supplemented": false
  }
}
```

Response `404` — 단지 없음

```json
{ "detail": { "code": "COMPLEX_NOT_FOUND", "message": "사람이 읽을 설명" } }
```

Response `429` — 게스트가 레이트리밋을 넘긴 경우 (로그인 사용자에겐 발생하지 않음)

```json
{ "detail": { "code": "GUEST_RATE_LIMITED", "message": "게스트는 10분에 2회까지 분석할 수 있어요. 잠시 후 다시 시도하거나 로그인해주세요." } }
```

Response `503` — LLM 미설정

```json
{ "detail": { "code": "LLM_NOT_CONFIGURED", "message": "사람이 읽을 설명" } }
```

Response `502` — LLM 호출 실패(`LLM_ERROR`) 또는 내부 데이터 조회 실패(`ANALYSIS_DATA_UNAVAILABLE`)

Response `504` — 분석 시간 초과

```json
{ "detail": { "code": "ANALYSIS_TIMEOUT", "message": "사람이 읽을 설명" } }
```

---

## 5. 관리자 — 데이터 수집 `[관리자]`

전부 `/api/admin` 하위, `role=admin` 필요.

`/collect/{kind}/call`·`/collect/apply`(실제 수집)가 지원하는 `kind`: `sale` · `rent` · `complex_list` · `complex_info` · `rematch` (5개)

---

### `GET /api/admin/datasets`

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

Query: `kind`, `state`, `sgg` (시군구 코드 5자리), `page` (기본 1), `size` (기본 20) — 전부 선택

`sggCd`/`dealYmd`는 작업의 `request_params`(lawd_cd·sigungu_code·sgg_cd, deal_ymd)에서 뽑은 대상 지역·월이며, 해당 값이 없는 작업(단지 상세 등)은 `null`.

Response `200`

```json
{
  "items": [
    {
      "id": 49,
      "kind": "sale",
      "method": "수동",
      "state": "success",
      "sggCd": "11680",
      "dealYmd": "202409",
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

### `GET /api/admin/coverage/summary`

서울(`11` 접두사) 시군구별로 DB에 실제 저장된 데이터와 마지막 수집 시도를 돌려준다. `/admin/status`(데이터 현황)의 지도/표가 사용한다.

Response `200`

```json
{
  "sidoPrefix": "11",
  "toYm": "202612",
  "districts": [
    {
      "sggCd": "11680",
      "sale": {
        "storedCount": 1234, "rangeFrom": "202301", "rangeTo": "202609",
        "lastCollectedAt": "...", "unmatchedCount": 12,
        "lastJob": { "state": "success", "requestedAt": "..." }
      },
      "rent": { "...": "sale과 같은 형태" },
      "complex": { "storedCount": 80, "lastCollectedAt": "...", "lastJob": { "state": "failed", "requestedAt": "..." } }
    }
  ]
}
```

- 데이터도 수집 시도도 없는 종류는 키 자체가 없다. 시도만 있고 저장된 데이터가 없으면 `storedCount: 0`과 `lastJob`만 있다.
- `toYm`: 이번 달.
- `unmatchedCount`: 단지와 연결되지 않은 거래 수. `lastJob`은 종류별(sale/rent/complex_list) 가장 최근 시도.

### `GET /api/admin/coverage/{sgg_cd}/months`

한 시군구의 월별 저장 건수.

Response `200`

```json
{
  "sggCd": "11680",
  "sale": [{ "ym": "202401", "count": 210, "lastCollectedAt": "..." }],
  "rent": [{ "ym": "202401", "count": 480, "lastCollectedAt": "..." }]
}
```

---

### `GET /api/admin/jobs/{job_id}`

Response `200`

```json
{
  "id": 49,
  "kind": "sale",
  "method": "수동",
  "state": "success",
  "requestParams": { "lawd_cd": "11680", "deal_ymd": "202409" },
  "httpStatus": 200,
  "requestedCount": 224,
  "addedCount": 47,
  "updatedCount": 3,
  "failedCount": 0,
  "errorTitle": null,
  "errorDetail": null,
  "rawResponse": "...",
  "requestedAt": "...",
  "respondedAt": "...",
  "durationMs": 209
}
```

Response `404`

```json
{ "detail": { "code": "JOB_NOT_FOUND", "message": "사람이 읽을 설명" } }
```

---

### `POST /api/admin/collect/{kind}/call`

외부 API를 실제 호출해 파싱/검증만 함. **DB는 변경하지 않음.**

Body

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

(`kind=complex_list` → `{"sigungu_code": "...", "page_no": 1, "num_of_rows": 100}` · `kind=complex_info` → `{"kapt_code": "A10027875", "detail": false}` · `kind=rematch` → `{"sgg_cd": "11680", "target": "sale"}`)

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

---

### `GET /api/admin/external-apis`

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

---

### `POST /api/admin/external-apis/{kind}/test`

가벼운 파라미터로 실제 서비스 함수 1회 호출해 연결 확인 (job 기록 안 남김)

`kind`: `sale`|`rent`|`complex_list`|`complex_info`|`official_price` 중 하나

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

Response `200`

```json
{ "id": 1, "name": "...", "email": "...", "role": "admin", "createdAt": "..." }
```

---

### `GET /api/admin/notification-settings`

Response `200`

```json
{ "failure": true, "complete": true, "weekly": false }
```

최초 조회 시 기본값으로 자동 생성.

---

### `PATCH /api/admin/notification-settings`

Body

```json
{ "failure": true, "complete": true, "weekly": false }
```

Response `200`

```json
{ "failure": true, "complete": true, "weekly": false }
```

---

## 6. 관리자 — 사용자 관리 `[관리자]`

전부 `/api/admin` 하위, `role=admin` 필요.

---

### `GET /api/admin/users/summary`

Response `200`

```json
{
  "totalUsers": 42,
  "adminUsers": 2,
  "guestCallsToday": 5,
  "guestActiveRecent": 3,
  "newUsers7d": 4
}
```

`guestActiveRecent`는 최근 2일간 호출한 서로 다른 게스트 IP 해시 수.

---

### `GET /api/admin/users`

Query: `q`(이메일 부분일치) · `role`(`user`|`admin`) · `page`(기본 1) · `size`(기본 50) — 전부 선택

Response `200`

```json
{
  "items": [
    {
      "id": 1,
      "email": "user@example.com",
      "name": "홍길동",
      "role": "user",
      "createdAt": "...",
      "favoriteCount": 2,
      "activeComplexName": "..."
    }
  ]
}
```

`favoriteCount`는 그 사용자의 관심 아파트 등록 수, `activeComplexName`은 `users.last_active_complex`가 가리키는 단지명(없으면 `null`). 목록 전체 건수(`total`)는 반환하지 않음(`/jobs`와 동일한 관례).

---

### `GET /api/admin/guests/summary`

게스트는 계정이 없어 IP 해시로만 식별되므로, 개인별이 아니라 집계로만 보여준다.

Response `200`

```json
{
  "callsToday": 5,
  "dailyTrend": [{ "date": "2026-12-01", "count": 3 }],
  "topIpHashes": [{ "ipHashPrefix": "a1b2c3d4e5", "count": 7 }]
}
```

`dailyTrend`는 최근 30일, `topIpHashes`는 호출이 많은 상위 10개 IP 해시의 앞 10자리만(원본 식별에 쓰지 않는 용도).

---

## 7. 외부 공식 API 연동 테스트 패스스루

인증 불필요. 국토교통부/브이월드 **원본 응답을 그대로** 돌려주는 구현 확인용 엔드포인트 — 고정된 응답 스키마 없음(각 공식 API 문서 참고). 프론트는 호출하지 않음.

| 경로                            | 외부 API                                     | 기본 Query                                                        |
| ------------------------------- | -------------------------------------------- | ----------------------------------------------------------------- |
| `GET /`                         | -                                            | 없음 — `{"message": "..."}` 반환                                  |
| `GET /api/test/complexes`       | AptListService4 `getSigunguAptList4`         | `sigungu_code=11680`, `page_no=1`, `num_of_rows=10`               |
| `GET /api/test/sales`           | RTMSDataSvcAptTrade `getRTMSDataSvcAptTrade` | `lawd_cd=11680`, `deal_ymd=202409`, `page_no=1`, `num_of_rows=10` |
| `GET /api/test/rents`           | RTMSDataSvcAptRent `getRTMSDataSvcAptRent`   | `lawd_cd=11680`, `deal_ymd=202409`, `page_no=1`, `num_of_rows=10` |
| `GET /api/test/apartment-info`  | AptBasisInfoServiceV5                        | `kapt_code=A10027875`, `detail=false`                             |
| `GET /api/test/official-prices` | 브이월드 `getApartHousingPriceAttr`          | `pnu`(필수, 19자리), `dong_nm`/`ho_nm`/`std_year`(선택)           |
