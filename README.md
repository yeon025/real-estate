# APT Analytics

아파트 실거래가·전월세·공시가격 데이터를 분석하는 프로젝트. 프론트엔드와 백엔드를 분리된 폴더로 관리합니다.

```text
estate/
├── backend/            # FastAPI + PostgreSQL, 공식 API 연동 + 사용자/관리자 API + AI 분석 에이전트
├── frontend/           # React + TypeScript + Vite + Tailwind
├── docker-compose.yml  # postgres + backend + frontend 한 번에 띄우기
└── API_SPEC.md         # 화면별 요청/응답 스펙 (실제 구현 기준)
```

## backend

국토교통부 공공데이터(단지 목록, 매매/전월세 실거래가, 공동주택 기본정보) + 브이월드(공동주택 공시가격) 공식 API를 연동하는 FastAPI + PostgreSQL 백엔드입니다. DB에 저장·가공한 데이터를 사용자/관리자 API(`/api/*`, 인증 포함)로 제공하고, 공식 API 연동 확인용 패스스루 엔드포인트(`/api/test/*`)도 포함합니다. 자세한 내용은 [backend/README.md](backend/README.md), 구현 배경은 [backend/docs/IMPLEMENTATION_PLAN.md](backend/docs/IMPLEMENTATION_PLAN.md), DB 테이블 목록은 [backend/docs/DATABASE.md](backend/docs/DATABASE.md) 참고.

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --no-access-log
```

Swagger UI: http://127.0.0.1:8000/docs

## AI 분석 에이전트

선택한 단지에 대한 자연어 질문(`POST /api/analysis`)에, Tool로 조회한 자료만 근거로 답하는 LLM 에이전트입니다. Tool calling 루프를 직접 구현했고(LangGraph 미사용), 호출 한도·출처 검증·수치 검증으로 답변을 제어하며, 평가 질문 세트로 품질을 측정합니다. 자세한 내용은 [backend/docs/AI_AGENT.md](backend/docs/AI_AGENT.md), [backend/docs/EVAL_RESULTS.md](backend/docs/EVAL_RESULTS.md) 참고.

## frontend

React + Vite 기반 사용자 대시보드 + 관리자 콘솔. 두 화면군 모두 실제 백엔드 API에 연동되어 있으며, 산정 기준이 아직 확정되지 않은 일부 수치(시장 인사이트 점수, 거래 `changePct`, 월세 환산가)만 `src/data/mock.ts`의 값을 그대로 쓴다. 상세는 `API_SPEC.md` 맨 아래 "프론트엔드 연동 현황" 섹션 참고.

```bash
cd frontend
npm install
npm run dev
```

## 한 번에 띄우기 (Docker Compose)

PostgreSQL + 백엔드 + 프론트엔드를 한 번에 실행하려면 `backend/.env`를 먼저 채운 뒤:

```bash
docker compose up --build
```
