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

    LOG_LEVEL: str = "INFO"
    # 응답 소요 시간이 이 값(ms)을 넘으면 INFO 로그를 WARNING으로 승격한다.
    SLOW_REQUEST_THRESHOLD_MS: int = 3000

    @property
    def admin_email_set(self) -> set[str]:
        return {e.strip().lower() for e in self.ADMIN_EMAILS.split(",") if e.strip()}


settings = Settings()
