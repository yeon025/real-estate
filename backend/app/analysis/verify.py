"""최종 답변의 숫자 검증. 답변에 쓰인 금액·비율이 Tool 결과(또는 사용자 질문)에 실제로 있는 값인지 대조한다.
LLM이 숫자를 잘못 옮기거나 단위를 틀리는 사고(예: 17억 -> 1억 7,000만원)를 잡기 위한 장치로, 막지 않고 경고만 한다."""

import re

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


def verify_numbers(answer_texts: list[str], tool_results: list[dict], question: str) -> list[str]:
    known: set[float] = set()
    for r in tool_results:
        _collect_numbers(r, known)
    for _, v in money_values(question):
        known.add(float(v))
    for _, v in percent_values(question):
        known.add(v)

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
    if not bad:
        return []
    shown = ", ".join(bad[:MAX_WARNINGS]) + (" 등" if len(bad) > MAX_WARNINGS else "")
    return [f"답변에 쓰인 일부 수치({shown})를 조회한 자료에서 확인하지 못했습니다. 원본 거래 내역과 대조해 보세요."]
