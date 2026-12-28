# APT Analytics Backend

FastAPI + PostgreSQL(SQLAlchemy 비동기 + Alembic) 기반 백엔드. 국토교통부 3종 + 브이월드 1종 공식 API 연동 테스트 엔드포인트(`/api/test/*`)와, 실제 DB에 저장된 데이터로 응답하는 사용자/관리자 API(`/api/*`)가 함께 들어있습니다.

다른 문서가 궁금한 걸 답해줍니다:
- `docs/IMPLEMENTATION_PLAN.md` — 왜 이렇게 설계/구현했는지, 뭘 보류했고 왜인지
- 루트 `API_SPEC.md` — 엔드포인트별 실제 요청/응답 계약
- `docs/DATABASE.md` — 테이블 구조, 컬럼, 단지 매칭 규칙

## 코드 구조

```
app/
├── main.py              # FastAPI 앱 생성, 라우터 등록, /api/test/* 패스스루 엔드포인트
├── config.py            # .env 설정 로딩
├── routers/             # HTTP 엔드포인트 — 요청 파싱 → services/collection 호출 → 응답 조립
│   ├── auth.py          # Google OAuth, JWT 발급 (API_SPEC.md 1장)
│   ├── complexes.py     # 단지 검색/즐겨찾기/거래/통계/공시가격 (사용자 API, API_SPEC.md 2~3장)
│   ├── analysis.py      # AI 분석 (API_SPEC.md 4장, 게스트 호출 가능 + IP 레이트리밋)
│   └── admin.py         # 데이터 수집 + 사용자 관리 (API_SPEC.md 5~6장, role=admin 전용)
├── services/            # 외부 공식 API(국토부 3종 + 브이월드) 실제 호출 + 응답 파싱
├── collection/
│   ├── pipeline.py      # call()(외부 API 호출+검증, DB 미변경) → apply()(DB 반영) 2단계 수집 파이프라인
│   ├── matching.py      # 매매/전월세 거래를 complexes 테이블에 연결하는 주소/이름 매칭 로직
│   └── parsing.py       # 국토부 XML, K-apt/브이월드 JSON 공통 파싱 유틸
├── auth/                # JWT 생성/검증, Google OAuth 코드 교환, 인증 의존성(deps.py)
└── db/
    ├── models.py        # SQLAlchemy 모델 (테이블 정의는 docs/DATABASE.md 참고)
    └── session.py       # 비동기 세션 팩토리(SessionLocal)
```

라우터 → 쿼리 함수가 끝인 단순 구조로, Repository/UnitOfWork 같은 중간 계층은 두지 않았습니다.

**데이터 수집 흐름(가장 먼저 이해해야 할 패턴)**: 관리자가 `POST /collect/{kind}/call`을 호출하면 외부 API를 실제로 호출해 파싱·검증만 하고 DB는 건드리지 않습니다(결과는 `collection_jobs`에 미리보기로 저장됨). 내용을 확인한 뒤 `POST /collect/apply`를 호출해야 비로소 `sale_transactions`/`rent_transactions`/`complexes` 등에 실제로 반영됩니다. 매매·전월세는 이 반영 시점에 `matching.py`가 주소(법정동+지번) 우선, 이름 정규화 폴백 순서로 `complex_id`를 채웁니다.

## 실행

루트에서 `docker compose up --build`로 Postgres+백엔드+프론트엔드를 한 번에 띄울 수도 있습니다(루트 `README.md` 참고). 아래는 백엔드만 로컬에서 직접 띄우는 방법입니다.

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
uvicorn app.main:app --reload --no-access-log
```

Swagger UI: http://127.0.0.1:8000/docs

## 환경변수 (`.env`)

`.env.example` 참고. 필수:
- `MOLIT_SERVICE_KEY` — 공공데이터포털(data.go.kr) 회원가입 후 `RTMSDataSvcAptTrade`(매매)·`RTMSDataSvcAptRent`(전월세)·`AptListService4`(단지목록)·`AptBasisInfoServiceV5`(단지상세) 4개 API를 각각 활용신청해서 승인받은 인코딩 키
- `VWORLD_API_KEY` / `VWORLD_DOMAIN` — 브이월드(vworld.kr) 오픈API 신청 시 발급되는 키 + 키 신청 시 등록한 도메인(기본값 `localhost`). `domain`을 안 보내면 공시가격 API가 `INCORRECT_KEY`를 반환하니 꼭 같이 설정할 것
- `DATABASE_URL` — 기본값은 위 Docker 컨테이너를 그대로 가리킴
- `JWT_SECRET` — 운영 배포 전 반드시 32바이트 이상의 랜덤 값으로 교체
- `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` — Google Cloud Console에서 OAuth 2.0 클라이언트(웹 애플리케이션) 생성 후 발급. `GOOGLE_REDIRECT_URI`와 Cloud Console의 "승인된 리디렉션 URI"는 `localhost`/`127.0.0.1`까지 글자 단위로 동일해야 함
- `FRONTEND_URL` — 구글 로그인 성공 후 돌려보낼 프론트엔드 주소 (기본값 `http://localhost:5173`)
- `ADMIN_EMAILS` — 콤마로 구분된 이메일. 최초 로그인 시 이 목록에 있으면 `role=admin`

## 마이그레이션

```bash
alembic upgrade head                                 # 최신 스키마로 적용
alembic revision --autogenerate -m "설명"             # app/db/models.py 변경 후 새 리비전 생성
```

autogenerate가 CHECK 제약 변경 같은 일부는 감지하지 못하므로, 생성된 리비전 파일은 항상 직접 열어서 확인하세요(docs/DATABASE.md 참고 — 실제로 CHECK 제약을 수동으로 추가해야 했던 적이 있음).

## 테스트

```bash
pytest                 # mock/단위 테스트만 (기본값) - 실제 DB(세이브포인트로 격리)는 쓰지만 외부망은 안 탐
pytest -m real_api     # 실제 국토교통부/브이월드 API를 호출하는 테스트까지 포함 (네트워크 필요)
```

`tests/conftest.py`의 `db_session` 픽스처는 매 테스트를 세이브포인트로 감쌌다가 끝나면 롤백합니다 — 테스트가 실제 개발 DB의 데이터를 남기거나 지우지 않습니다.
