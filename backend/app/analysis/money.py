"""금액 표기 정규화. 내부 데이터 단위는 만원이라 LLM이 '85,000만 원'처럼 쓰기 쉬워서 '8억 5,000만원'으로 바꾼다."""
import re

# '85,000만원', '85000만 원'. 앞이 숫자/소수점/'억'이면(이미 억 단위가 붙은 표기) 건드리지 않는다.
_MANWON = re.compile(r"(?<![\d.,])(?<!억 )(?<!억)(\d{1,3}(?:,\d{3})+|\d+)\s*만\s*원")


def _repl(m: re.Match) -> str:
    manwon = int(m.group(1).replace(",", ""))
    if manwon < 10000:
        return m.group(0)
    eok, man = divmod(manwon, 10000)
    if man == 0:
        return f"{eok:,}억원"
    return f"{eok:,}억 {man:,}만원"


def format_money_text(text: str) -> str:
    text = _MANWON.sub(_repl, text)
    return re.sub(r"(\d)만 원", r"\1만원", text)


def format_manwon(manwon: int | float | None) -> str | None:
    """만원 단위 숫자를 '11억 7,800만원' 형태로. Tool 결과에 함께 실어 LLM이 단위를 헷갈리지 않게 한다."""
    if manwon is None:
        return None
    n = int(round(manwon))
    sign = "-" if n < 0 else ""
    eok, man = divmod(abs(n), 10000)
    if eok and man:
        return f"{sign}{eok:,}억 {man:,}만원"
    if eok:
        return f"{sign}{eok:,}억원"
    return f"{sign}{man:,}만원"
