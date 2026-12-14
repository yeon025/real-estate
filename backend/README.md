# APT Analytics Backend

FastAPI + PostgreSQL(SQLAlchemy 비동기 + Alembic) 기반 백엔드. 국토교통부 3종 + 브이월드 1종 공식 API 연동 테스트 엔드포인트(`/api/test/*`)와, 실제 DB에 저장된 데이터로 응답하는 사용자/관리자 API(`/api/*`)가 함께 들어있습니다.

구현 배경·분류·보류 사유는 `IMPLEMENTATION_PLAN.md`, 실제 API 계약은 루트의 `API_SPEC.md`, DB 테이블 목록은 `DATABASE.md`를 참고하세요.

## 실행

### 1. PostgreSQL 준비 (Docker)

```bash
docker run -d --name apt-analytics-postgres \
  -e POSTGRES_USER=apt_analytics \
  -e POSTGRES_PASSWORD=apt_analytics_dev \
  -e POSTGRES_DB=apt_analytics \
  -p 5433:5432 \
  -v apt-analytics-pgdata:/var/lib/postgresql/data \
  postgres:16-alpine
```
(이미 만들어 둔 적이 있다면 `docker start apt-analytics-postgres`로 재시작)

### 2. Python 환경 + 마이그레이션

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
```

### 3. 서버 실행

```bash
uvicorn app.main:app --reload
```

Swagger UI: http://127.0.0.1:8000/docs

## 환경변수 (`.env`)

`.env.example` 참고. 필수:
- `MOLIT_SERVICE_KEY` — 공공데이터포털 인코딩 키
- `VWORLD_API_KEY` / `VWORLD_DOMAIN` — 브이월드 키 + 키 신청 시 등록한 도메인(기본값 `localhost`). `domain`을 안 보내면 공시가격 API가 `INCORRECT_KEY`를 반환한다 — 지금은 해결된 상태 (아래 "해결: 브이월드 `INCORRECT_KEY`" 참고)
- `DATABASE_URL` — 기본값은 위 Docker 컨테이너를 그대로 가리킴
- `JWT_SECRET` — 운영 배포 전 반드시 32바이트 이상의 랜덤 값으로 교체
- `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` — Google Cloud Console에서 발급. `GOOGLE_REDIRECT_URI`와 Cloud Console의 "승인된 리디렉션 URI"는 `localhost`/`127.0.0.1`까지 글자 단위로 동일해야 함
- `FRONTEND_URL` — 구글 로그인 성공 후 돌려보낼 프론트엔드 주소 (기본값 `http://localhost:5173`)
- `ADMIN_EMAILS` — 콤마로 구분된 이메일. 최초 로그인 시 이 목록에 있으면 `role=admin`

## 테스트

```bash
pytest                 # mock/단위 테스트만 (기본값) - 실제 DB(세이브포인트로 격리)는 쓰지만 외부망은 안 탐
pytest -m real_api     # 실제 국토교통부/브이월드 API를 호출하는 테스트까지 포함 (네트워크 필요)
```

`tests/conftest.py`의 `db_session` 픽스처는 매 테스트를 세이브포인트로 감쌌다가 끝나면 롤백합니다 — 테스트가 실제 개발 DB의 데이터를 남기거나 지우지 않습니다.

## 엔드포인트와 확인된 상태

전체 엔드포인트 경로·요청/응답 계약은 루트 `API_SPEC.md` 참고 (`/docs`의 Swagger UI도 동일). 여기서는 API_SPEC.md에 없는, 실제로 호출해보며 확인한 내용만 남긴다.

`/api/test/*` 5개(공식 API 패스스루, API_SPEC.md 5장)는 전부 실제 호출로 정상 동작 확인됨 — 공시가격은 처음엔 `INCORRECT_KEY`였고 그 경위는 아래 참고.

`GET /api/admin/collect/{kind}/call` → `POST /api/admin/collect/apply` 흐름(API_SPEC.md 4장)으로 직접 서버를 실행하며 아래 명령으로 실데이터 수집까지 확인했습니다(요약):

```
complex_list(강남구, 50개) → apply → sale(강남구 2024.09, 50건) → apply (47 insert / 3 update, 6건 실제 단지 매칭)
→ rent(동일 지역, 30건) → apply (29 insert / 1 update)
→ GET /api/complexes/{id}/stats, /transactions, /monthly 전부 실데이터로 정확히 응답 확인
→ complex_list(서초구, 200개) → apply (200 insert)
→ official_price(서초구 방배동 롯데캐슬아르떼, 특정 동/호 2014~2022년치) → apply (8 insert / 2 update, 2014/2015년이 두 번 들어있던 원본 중복이 자연키 UNIQUE로 자동 처리됨)
   → 이 PNU의 단지명("롯데캐슬아르떼")이 복합 목록의 단지명("방배롯데캐슬아르떼")과 글자가 달라 실제로는 매칭 안 됨(complex_id = NULL) — 매칭 규칙이 의도대로 "모르면 연결 안 함"으로 동작한 것까지 확인
→ GET /api/complexes/{id}/official-price/units·/history 그룹핑·전년대비 변동률 계산은 tests/test_api.py로 별도 검증(실 PNU는 매칭 안 돼서 라이브 데모로는 빈 응답만 확인 가능했음)
```

### 알아낸 것 (URL 패턴)

data.go.kr 상세페이지의 "호출 주소"는 서비스 기본 URL만 보여주고 실제 오퍼레이션 경로를 생략한다. 실제로는 아래 패턴으로 호출해야 한다.

```
{기본 URL}/get{서비스명}
```

예: `https://apis.data.go.kr/1613000/RTMSDataSvcAptTrade` + `/getRTMSDataSvcAptTrade`

이 접미사 없이 호출하면 서비스키 유효 여부와 무관하게 `NO_OPENAPI_SERVICE_ERROR`(reasonCode 12)가 반환된다 (서비스키를 아예 빼거나 틀린 값을 넣어도 동일한 에러가 나는 것으로 확인 — 즉 이 에러는 키 문제가 아니라 URL 문제임).

### JSON API는 숫자를 문자열이 아니라 실제 숫자로 준다

`AptBasisInfoServiceV5`(JSON)는 `kaptdaCnt` 같은 필드를 `182.0`처럼 **숫자 타입**으로 반환하는데, XML 기반 API(매매/전월세)는 전부 문자열(`"182"`)로 준다. `app/collection/parsing.py`의 파서가 처음에는 문자열만 가정하고 있어서 `kind=complex_info`를 실제로 호출했을 때 파싱 에러가 났다 — `tests/test_real_apis.py`로 실제 호출해보고서야 발견한 문제이며, 두 타입 모두 받아들이도록 고쳤다.

### 해결: 브이월드 `INCORRECT_KEY`

처음에는 `getApartHousingPriceAttr`(공동주택가격 속성정보, NED 데이터 API)만 `INCORRECT_KEY`를 반환했다. 같은 키로 브이월드 검색(search) API를 호출하면 인증은 통과하고 다른 파라미터 오류만 남아서, 키 자체는 유효하다는 것까지는 확인했었다.

**원인**: 브이월드가 제공하는 공식 샘플 코드(활용신청 상세 > 기능 테스트 버튼)를 확인해보니 `key` 외에 `domain`(키 신청 시 등록한 사이트 URL)이 필수 파라미터였다. 우리 코드는 `key`/`pnu`만 보내고 `domain`/`format`/`numOfRows`/`pageNo`를 전혀 보내지 않아서 생긴 문제였다.

**해결**: `VWORLD_DOMAIN` 환경변수(키 신청 시 등록한 도메인, 기본값 `localhost`)를 추가하고 `app/services/official_price_service.py`에서 `domain`/`format=json`/`numOfRows`/`pageNo`를 같이 보내도록 고쳤다. 이제 실제 공시가격 데이터가 정상 반환된다 (`tests/test_real_apis.py::test_vworld_official_price_against_real_api`로 확인).

**(갱신) 공시가격 기능은 그 뒤 실제로 구현했다** — 엔드포인트는 API_SPEC.md 3장, 구현 경위는 `IMPLEMENTATION_PLAN.md` 9.1 참고.

### 확인하지 못한 것 (낮은 확신도)

- `apartment_info_service.py`의 두 오퍼레이션 경로(`getAphusBassInfoV5`, `getAphusDtlInfoV5`)와 `complex_service.py`의 `getSigunguAptList4`는 실제 호출로 데이터가 정상 반환되는 것까지 확인했지만, 공식 명세 문서 자체를 찾아 대조하지는 못했다. 다른 시/도/법정동/도로명 단위 조회 오퍼레이션(`AptListService4`의 나머지 기능)은 구현하지 않았다.
- `getApartHousingPriceAttr`의 `dongNm`/`hoNm`/`stdrYear`/`domain`은 브이월드 공식 샘플 코드로 필요성은 확인했지만, 각 파라미터의 형식 제약(글자 수, 허용 문자 등)까지는 공식 문서로 확인하지 못했다.
