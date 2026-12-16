"""정책 자료의 제목/요약 텍스트에서 시행일과 적용 지역을 '명시된 경우에만' 뽑아낸다. 추정하지 않는다.
(보도자료 본문은 첨부파일에 있어 여기서는 제목과 페이지에 보이는 요약만 본다 → 확인 못 하면 None/unknown)"""

import re
from datetime import date

_DATE = r"(\d{4})\s*[.\-년]\s*(\d{1,2})\s*[.\-월]\s*(\d{1,2})\s*일?\.?"
# '2026.1.1. 시행', '2026년 1월 1일부터 시행/적용'
_EFFECTIVE_AFTER = re.compile(_DATE + r"\s*(?:부터\s*)?(?:시행|적용)")
# '시행일: 2026.1.1.', '시행(2026.1.1)'
_EFFECTIVE_BEFORE = re.compile(r"시행(?:일|시기)?\s*[:：(]?\s*" + _DATE)

SIDO_SHORT = {
    "서울": "서울", "경기": "경기", "인천": "인천", "부산": "부산", "대구": "대구", "광주": "광주", "대전": "대전",
    "울산": "울산", "세종": "세종", "강원": "강원", "충북": "충북", "충남": "충남", "충청북도": "충북", "충청남도": "충남",
    "전북": "전북", "전남": "전남", "전라북도": "전북", "전라남도": "전남", "경북": "경북", "경남": "경남",
    "경상북도": "경북", "경상남도": "경남", "제주": "제주",
}
_SIDO_PATTERN = re.compile("|".join(sorted(SIDO_SHORT, key=len, reverse=True)))
METRO = {"서울", "경기", "인천"}


def extract_effective_date(text: str) -> str | None:
    for pattern in (_EFFECTIVE_AFTER, _EFFECTIVE_BEFORE):
        m = pattern.search(text or "")
        if m:
            try:
                return date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
            except ValueError:
                continue
    return None


def implementation_status(effective_at: str | None, today: date | None = None) -> str:
    """발표와 시행을 구분한다. 텍스트에 시행일이 명시된 경우에만 판단하고, 그 외에는 unconfirmed."""
    if not effective_at:
        return "unconfirmed"
    return "scheduled" if date.fromisoformat(effective_at) > (today or date.today()) else "effective_date_passed"


def extract_target_regions(text: str) -> list[str] | None:
    """텍스트에 '명시된' 지역만(시도 약칭, 수도권, 전국). 없으면 None - '전국'이라고 추정하지 않는다."""
    found: list[str] = []
    if "전국" in text:
        found.append("전국")
    if text.count("수도권") > text.count("비수도권"):  # '비수도권'만 있는 경우는 제외
        found.append("수도권")
    for m in _SIDO_PATTERN.finditer(text):
        short = SIDO_SHORT[m.group(0)]
        if short not in found:
            found.append(short)
    return found or None


def split_complex_region(address: str | None) -> tuple[str | None, str | None]:
    """'서울특별시 강동구 암사동 509' -> ('서울', '강동구')"""
    if not address:
        return None, None
    tokens = address.split()
    sido = next((SIDO_SHORT[tokens[0][:n]] for n in (4, 3, 2) if tokens and tokens[0][:n] in SIDO_SHORT), None)
    sigungu = next((t for t in tokens[1:3] if t.endswith(("구", "시", "군"))), None)
    return sido, sigungu


def region_match(text: str, targets: list[str] | None, sido: str | None, sigungu: str | None) -> str:
    """정책의 명시된 적용 지역이 분석 대상 단지에 해당하는지. matched / not_matched / unknown.
    제목·요약에 지역이 안 나오면 unknown(적용 여부를 확인하지 못함)이다."""
    if not sido and not sigungu:
        return "unknown"
    if sigungu and sigungu in text:
        return "matched"
    if not targets:
        return "unknown"
    if "전국" in targets or (sido and sido in targets) or ("수도권" in targets and sido in METRO):
        return "matched"
    return "not_matched"
