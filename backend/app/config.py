from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    MOLIT_SERVICE_KEY: str
    VWORLD_API_KEY: str
    # 브이월드 인증키 신청 시 등록한 도메인/사이트 URL. NED 데이터 API는 이 값을 요청에 같이 보내야 한다.
    VWORLD_DOMAIN: str = "localhost"

    DATABASE_URL: str = "postgresql+asyncpg://apt_analytics:apt_analytics_dev@localhost:5433/apt_analytics"

    JWT_SECRET: str = "dev-only-secret-change-me-before-deploying-32bytes+"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60 * 24 * 7

    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = "http://127.0.0.1:8000/api/auth/google/callback"

    # 구글 로그인 성공 후 브라우저를 돌려보낼 프론트엔드 주소 (GET /api/auth/google/callback에서 사용).
    FRONTEND_URL: str = "http://localhost:5173"

    # 이 이메일 목록에 해당하면 최초 로그인 시 role=admin 으로 생성된다.
    ADMIN_EMAILS: str = ""

    # --- AI 분석 에이전트 (POST /api/analysis) ---
    # 비어 있으면 분석 API가 503(LLM_NOT_CONFIGURED)을 반환한다. 지원: openai | anthropic | google
    LLM_PROVIDER: str = ""
    LLM_MODEL: str = ""
    LLM_API_KEY: str = ""
    # 비어 있으면 예비 모델 없음. 주 모델이 503 등 일시 장애일 때 같은 제공자/키로 이 모델을 한 번 더 시도한다.
    LLM_FALLBACK_MODEL: str = ""
    # 네이버 검색 API(뉴스/웹문서) - NAVER API HUB(NCP) Application 키: Client ID / Client Secret
    NAVER_CLIENT_ID: str = ""
    NAVER_CLIENT_SECRET: str = ""
    # 한국은행 ECOS OpenAPI 인증키
    ECOS_API_KEY: str = ""
    # 첫 Tool 호출 이후 추가로 허용하는 Tool 호출 횟수(프롬프트가 아니라 코드에서 강제)
    AGENT_MAX_FOLLOWUP_CALLS: int = 3
    AGENT_MAX_INITIAL_CALLS: int = 6
    AGENT_MAX_LLM_CALLS: int = 8
    AGENT_MAX_EXTERNAL_API_CALLS: int = 40
    AGENT_TOOL_TIMEOUT_SEC: float = 20.0
    AGENT_TOTAL_TIMEOUT_SEC: float = 120.0
    # 최종 답변에 Tool 결과로 확인되지 않은 수치가 있으면 한 번만 다시 쓰게 한다(LLM 호출 1회 추가, AGENT_MAX_LLM_CALLS 한도 포함).
    AGENT_NUMBER_REWRITE: bool = True

    # 게스트(비로그인) /api/analysis 호출 레이트리밋. IP 해시 기준으로 세고, 둘 중 하나라도 넘으면 429.
    GUEST_ANALYSIS_LIMIT_SHORT: int = 2
    GUEST_ANALYSIS_LIMIT_SHORT_WINDOW_MIN: int = 10
    GUEST_ANALYSIS_LIMIT_DAILY: int = 10

    LOG_LEVEL: str = "INFO"
    # 응답 소요 시간이 이 값(ms)을 넘으면 INFO 로그를 WARNING으로 승격한다.
    SLOW_REQUEST_THRESHOLD_MS: int = 3000

    @property
    def admin_email_set(self) -> set[str]:
        return {e.strip().lower() for e in self.ADMIN_EMAILS.split(",") if e.strip()}


settings = Settings()
