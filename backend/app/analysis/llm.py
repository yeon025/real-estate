"""LLM 제공자 선택. LLM_PROVIDER / LLM_MODEL / LLM_API_KEY 설정으로 바꾼다(코드 수정 불필요).
Claude Code 구독과 Anthropic API는 별개라서, 어떤 제공자를 쓸지는 설정으로만 정한다."""

import logging

from app.config import settings

logger = logging.getLogger(__name__)

# 제공자 쪽 일시 장애(과부하/요청 한도/게이트웨이 오류). 재시도와 예비 모델 전환의 기준.
LLM_TRANSIENT_CODES = {429, 500, 502, 503, 504}


def error_code(exc: Exception):
    """제공자 예외에서 HTTP 상태 코드를 꺼낸다. 일부 SDK 예외(GoogleRateLimitError 등)는 code 필드가 없어 클래스 이름으로 보완한다."""
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if code:
        return code
    name = type(exc).__name__.lower()
    if "ratelimit" in name or "resourceexhausted" in name:
        return 429
    if "unavailable" in name or "overloaded" in name:
        return 503
    return None


class LLMNotConfigured(Exception):
    pass


SUPPORTED_PROVIDERS = ("openai", "anthropic", "google")


class _WithFallback:
    """주 모델이 일시 장애(503 등)로 실패하면 같은 제공자의 예비 모델로 한 번 더 호출한다."""

    def __init__(self, primary, fallback, fallback_model: str):
        self._primary, self._fallback, self._model = primary, fallback, fallback_model

    async def ainvoke(self, messages):
        try:
            return await self._primary.ainvoke(messages)
        except Exception as exc:
            code = error_code(exc)
            if code not in LLM_TRANSIENT_CODES:
                raise
            logger.warning(f"LLM 주 모델 일시 오류, 예비 모델로 전환 | error_type={type(exc).__name__} | code={code} | fallback={self._model}")
            return await self._fallback.ainvoke(messages)


class FallbackLLM:
    """agent가 쓰는 두 메서드(bind_tools / with_structured_output)만 감싼다."""

    def __init__(self, primary, fallback, fallback_model: str):
        self._primary, self._fallback, self._model = primary, fallback, fallback_model

    def bind_tools(self, tools):
        return _WithFallback(self._primary.bind_tools(tools), self._fallback.bind_tools(tools), self._model)

    def with_structured_output(self, schema):
        return _WithFallback(
            self._primary.with_structured_output(schema), self._fallback.with_structured_output(schema), self._model
        )


def _build(model: str):
    provider = settings.LLM_PROVIDER.strip().lower()
    if not provider or not settings.LLM_MODEL or not settings.LLM_API_KEY:
        raise LLMNotConfigured("LLM_PROVIDER / LLM_MODEL / LLM_API_KEY가 설정되지 않았습니다.")

    if provider == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=model, api_key=settings.LLM_API_KEY, temperature=0, timeout=60, max_retries=1)
    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(
            model=model, api_key=settings.LLM_API_KEY, temperature=0, timeout=60, max_retries=1, max_tokens=4096
        )
    if provider == "google":
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(model=model, google_api_key=settings.LLM_API_KEY, temperature=0, timeout=60, max_retries=1)
    raise LLMNotConfigured(f"지원하지 않는 LLM_PROVIDER입니다: '{settings.LLM_PROVIDER}'. 지원: {', '.join(SUPPORTED_PROVIDERS)}")


def build_llm():
    primary = _build(settings.LLM_MODEL)
    fallback_model = settings.LLM_FALLBACK_MODEL.strip()
    if not fallback_model or fallback_model == settings.LLM_MODEL:
        return primary
    return FallbackLLM(primary, _build(fallback_model), fallback_model)
