"""시스템 프롬프트의 구조(허용된 헤더)와, Tool 결과 필드명이 원칙인 양 하드코딩되지 않았는지를 지키는 테스트.
특정 Tool의 사용 조건처럼 그 Tool 자체에 관한 안내는 [특정 질문 대응 원칙]에 두고,
Tool 결과의 개별 필드명(roi_pct 등)에 기반한 해석 지침은 Tool 설명과 결과의 answer_guide에 둔다."""

import re

from app.analysis import agent as agent_mod

ALLOWED_HEADERS = {"[분석 대상 단지]", "[공통 Tool 사용 원칙]", "[답변 원칙]", "[특정 질문 대응 원칙]"}


def _prompt_source() -> str:
    import inspect
    return inspect.getsource(agent_mod)


def test_system_prompt_headers_are_general_only():
    src = _prompt_source()
    start = src.index("[분석 대상 단지]")
    end = src.index('"""', start)
    headers = set(re.findall(r"^\[[^\]\n]+\]$", src[start:end], flags=re.M))
    assert headers == ALLOWED_HEADERS


def test_prompt_has_no_tool_specific_field_names():
    src = _prompt_source()
    start = src.index("[분석 대상 단지]")
    body = src[start:src.index('"""', start)]
    for word in ("roi_pct", "price_rank_pct", "around_date_hint", "region_match"):
        assert word not in body, word
