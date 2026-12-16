import pytest

from app.analysis.llm import FallbackLLM


class _Err(Exception):
    def __init__(self, code):
        super().__init__("err")
        self.code = code


class _Model:
    def __init__(self, name, fail_code=None):
        self.name, self.fail_code, self.calls = name, fail_code, 0

    def bind_tools(self, tools):
        return self

    def with_structured_output(self, schema):
        return self

    async def ainvoke(self, messages):
        self.calls += 1
        if self.fail_code:
            raise _Err(self.fail_code)
        return self.name


async def test_fallback_used_on_transient_error():
    primary, fallback = _Model("primary", 503), _Model("fallback")
    out = await FallbackLLM(primary, fallback, "fb").bind_tools([]).ainvoke([])
    assert out == "fallback" and primary.calls == 1 and fallback.calls == 1


async def test_primary_used_when_healthy():
    primary, fallback = _Model("primary"), _Model("fallback")
    out = await FallbackLLM(primary, fallback, "fb").with_structured_output(None).ainvoke([])
    assert out == "primary" and fallback.calls == 0


async def test_non_transient_error_does_not_fall_back():
    primary, fallback = _Model("primary", 400), _Model("fallback")
    with pytest.raises(_Err):
        await FallbackLLM(primary, fallback, "fb").bind_tools([]).ainvoke([])
    assert fallback.calls == 0


def test_error_code_falls_back_to_exception_class_name():
    from app.analysis.llm import error_code

    class GoogleRateLimitError(Exception):
        pass

    class ModelUnavailableError(Exception):
        pass

    assert error_code(GoogleRateLimitError("x")) == 429
    assert error_code(ModelUnavailableError("x")) == 503
    assert error_code(_Err(503)) == 503
    assert error_code(ValueError("x")) is None
