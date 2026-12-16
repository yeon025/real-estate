"""필수 Tool 보충 조회. LLM의 Tool 선택을 기본으로 하되, 질문이 분명히 요구하는 핵심 자료(매매가/전세·월세/금리)를
LLM이 빠뜨렸을 때만 코드가 기본 인자로 대신 조회한다. 어떤 Tool을 보충했는지는 응답(meta.supplemented)에 남긴다.

판단은 단순 키워드 기준이다(분류 오류가 있어도 '자료가 하나 더 붙는' 정도의 영향만 있도록 보수적으로 둔다)."""

import re
from datetime import date

SALE_WORDS = ("매매", "실거래", "시세", "집값", "아파트값", "매매가")
PRICE_WORDS = ("가격", "상승", "하락", "올랐", "떨어", "내렸", "오른", "추이", "변동", "얼마")
RENT_WORDS = ("전세", "월세", "보증금", "임대")
RATE_WORDS = ("금리", "이자", "기준금리", "주담대", "주택담보")
MORTGAGE_WORDS = ("대출", "주담대", "주택담보")
PURCHASE_WORDS = ("샀", "매수", "구매", "매입", "분양받")


def _has(question: str, words: tuple[str, ...]) -> bool:
    return any(w in question for w in words)


def classify(question: str) -> dict[str, bool]:
    rent = _has(question, RENT_WORDS)
    sale = _has(question, SALE_WORDS) or (_has(question, PRICE_WORDS) and not rent)
    return {
        "sale": sale,
        "rent": rent,
        "rate": _has(question, RATE_WORDS),
        "mortgage_rate": _has(question, MORTGAGE_WORDS) and _has(question, RATE_WORDS),
        "wolse": "월세" in question,
        "jeonse": "전세" in question or not "월세" in question,
        "purchase": _has(question, PURCHASE_WORDS),
    }


def _ym(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def _shift(d: date, months: int) -> date:
    total = d.year * 12 + (d.month - 1) + months
    return date(total // 12, total % 12 + 1, 1)


def question_years(question: str) -> tuple[int, int] | None:
    """질문에 명시된 연도 범위('2022', '21년', '22년 11월'). 없으면 None."""
    years = [int(y) for y in re.findall(r"(?<!\d)(20\d{2})(?!\d)", question)]
    years += [2000 + int(y) for y in re.findall(r"(?<!\d)(\d{2})\s*년", question) if 10 <= int(y) <= 40]
    years = [y for y in years if 2006 <= y <= date.today().year]
    return (min(years), max(years)) if years else None


def default_period(question: str, known_periods: list[dict], today: date | None = None) -> tuple[str, str]:
    """보충 조회 기간. 이미 조회된 Tool 결과의 기간 > 질문에 적힌 연도 > 최근 12개월 순."""
    today = today or date.today()
    if known_periods:
        return min(p["from"][:7] for p in known_periods), max(p["to"][:7] for p in known_periods)
    years = question_years(question)
    if years:
        end = min(date(years[1], 12, 1), today.replace(day=1))
        return f"{years[0]}-01", _ym(end)
    return _ym(_shift(today.replace(day=1), -11)), _ym(today)


def missing_calls(
    question: str,
    ok_runs: list[tuple[str, dict, dict]],
    attempted: list[tuple[str, dict]] | None = None,
    today: date | None = None,
) -> list[tuple[str, dict]]:
    """질문이 요구하지만 아직 시도조차 하지 않은 필수 Tool 호출 목록.
    ok_runs: 성공한 실행 (이름, 인자, 결과) / attempted: 성공·실패와 관계없이 실행을 시도한 (이름, 인자).
    LLM이 이미 시도했다가 실패한 Tool은 다시 부르지 않는다(같은 실패를 반복할 뿐이므로)."""
    want = classify(question)
    tried = list(attempted) if attempted is not None else [(n, a) for n, a, _ in ok_runs]
    names = {n for n, _ in tried}
    periods = [
        r["period"]
        for _, _, r in ok_runs
        if isinstance(r.get("period"), dict) and r["period"].get("from") and r["period"].get("to")
    ]
    date_from, date_to = default_period(question, periods, today)
    calls: list[tuple[str, dict]] = []

    # 가격·전세 요구는 월별 시계열(차트의 재료)을 주는 get_sale_data/get_rent_data로만 충족된다.
    # get_price_statistics(기간 비교)는 시계열이 없어 대신하지 못한다.
    if want["sale"] and "analyze_purchase" not in names and "get_sale_data" not in names:
        calls.append(("get_sale_data", {"date_from": date_from, "date_to": date_to}))
    if want["rent"] and "analyze_purchase" not in names:
        have_rent = {a.get("rent_type") for n, a in tried if n == "get_rent_data"}
        if want["jeonse"] and "전세" not in have_rent:
            calls.append(("get_rent_data", {"rent_type": "전세", "date_from": date_from, "date_to": date_to}))
        if want["wolse"] and "월세" not in have_rent:
            calls.append(("get_rent_data", {"rent_type": "월세", "date_from": date_from, "date_to": date_to}))
    if want["rate"]:
        have_ind = {a.get("indicator") for n, a in tried if n == "get_economic_data"}
        for ind in ["mortgage_rate"] if want["mortgage_rate"] else ["base_rate"]:
            if ind not in have_ind:
                calls.append(("get_economic_data", {"indicator": ind, "date_from": date_from, "date_to": date_to}))
    return calls
