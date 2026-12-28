"""최종 답변의 숫자 검증. 답변에 쓰인 금액·비율이 Tool 결과(또는 사용자 질문)에 실제로 있는 값인지 대조한다.
LLM이 숫자를 잘못 옮기거나 단위를 틀리는 사고(예: 154,500만원 -> 1억 5,450만원)를 잡기 위한 장치다.
답변을 막지는 않는다. 에이전트가 이 결과로 최종 답변을 한 번 다시 쓰게 하고(agent.py), 그래도 남으면 경고로 알린다."""

import re

from app.analysis.money import format_manwon

# '8억 5,000만원', '12억원', '9,500만원', '85,000만 원'
_MONEY = re.compile(r"(?<![\d,.])(?:(\d[\d,]*)\s*억(?:\s*(\d[\d,]*)\s*만)?\s*원?|(\d[\d,]*)\s*만\s*원)")
_PERCENT = re.compile(r"(?<![\d.])(-?\d+(?:\.\d+)?)\s*%")
PCT_TOLERANCE = 0.6  # '약 65%' 같은 반올림 표현을 허용
MAX_WARNINGS = 6


def _to_int(s: str) -> int:
    return int(s.replace(",", ""))


def money_values(text: str) -> list[tuple[str, int]]:
    out = []
    for m in _MONEY.finditer(text):
        if m.group(3) is not None:
            val = _to_int(m.group(3))
        else:
            val = _to_int(m.group(1)) * 10000 + (_to_int(m.group(2)) if m.group(2) else 0)
        out.append((m.group(0).strip(), val))
    return out


def percent_values(text: str) -> list[tuple[str, float]]:
    return [(m.group(0).strip(), float(m.group(1))) for m in _PERCENT.finditer(text)]


def _collect_numbers(obj, acc: set[float]) -> None:
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        acc.add(float(obj))
    elif isinstance(obj, dict):
        for v in obj.values():
            _collect_numbers(v, acc)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _collect_numbers(v, acc)
    elif isinstance(obj, str):
        # 문자열 안의 금액 표기('11억 7,800만원')도 근거 값으로 인정
        for _, v in money_values(obj):
            acc.add(float(v))
        for _, v in percent_values(obj):
            acc.add(v)


def _known_numbers(tool_results: list[dict], question: str) -> set[float]:
    known: set[float] = set()
    for r in tool_results:
        _collect_numbers(r, known)
    for _, v in money_values(question):
        known.add(float(v))
    for _, v in percent_values(question):
        known.add(v)
    return known


def find_unverified(answer_texts: list[str], tool_results: list[dict], question: str) -> list[str]:
    """답변에 쓰였지만 Tool 결과(또는 질문)에서 확인되지 않은 금액·비율 표기를 처음 나온 순서대로 돌려준다."""
    known = _known_numbers(tool_results, question)

    def amount_known(v: int) -> bool:
        return any(abs(k - v) <= max(1.0, v * 0.0005) for k in known)  # 만원 단위 반올림 오차 허용

    def pct_known(v: float) -> bool:
        return any(abs(k - v) <= PCT_TOLERANCE or abs(abs(k) - abs(v)) <= PCT_TOLERANCE for k in known)

    bad: list[str] = []
    for text in answer_texts:
        for raw, v in money_values(text):
            if v >= 1000 and not amount_known(v) and raw not in bad:
                bad.append(raw)
        for raw, v in percent_values(text):
            if not pct_known(v) and raw not in bad:
                bad.append(raw)
    return bad


def scale_hints(bad: list[str], tool_results: list[dict], question: str) -> list[str]:
    """확인되지 않은 금액이 자료에 있는 값과 '자릿수만' 다르면(예: 1억 5,450만원 <-> 15억 4,500만원) 그 값을 짚어 준다.
    LLM이 154,500만원을 옮기다 15,450만원으로 쓰는 식의 자릿수 실수를 되돌리기 위한 힌트다."""
    known = {k for k in _known_numbers(tool_results, question) if k >= 1000 and float(k).is_integer()}
    hints = []
    for raw in bad:
        vals = [v for r, v in money_values(raw) if r == raw]
        if not vals:
            continue
        v = vals[0]
        near = sorted(int(k) for k in known if any(abs(k - v * f) < 0.5 for f in (10, 100, 0.1, 0.01)))
        if near:
            hints.append(f"'{raw}'은(는) 자료에 있는 {' 또는 '.join(format_manwon(n) for n in near)}의 자릿수를 잘못 옮긴 것일 수 있습니다.")
    return hints


def verify_numbers(answer_texts: list[str], tool_results: list[dict], question: str) -> list[str]:
    bad = find_unverified(answer_texts, tool_results, question)
    if not bad:
        return []
    shown = ", ".join(bad[:MAX_WARNINGS]) + (" 등" if len(bad) > MAX_WARNINGS else "")
    return [f"답변에 쓰인 일부 수치({shown})를 조회한 자료에서 확인하지 못했습니다. 원본 거래 내역과 대조해 보세요."]
