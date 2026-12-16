import pytest

from app.analysis.money import format_money_text


@pytest.mark.parametrize(
    "src,expected",
    [
        ("85,000만 원에 거래", "8억 5,000만원에 거래"),
        ("110,000만 원", "11억원"),
        ("85000만원", "8억 5,000만원"),
        ("9,500만원", "9,500만원"),
        ("8억 5,000만원", "8억 5,000만원"),
        ("8억5,000만원", "8억5,000만원"),
        ("15억 2,500만 원", "15억 2,500만원"),
        ("125,500만 원, 99,000만 원", "12억 5,500만원, 9억 9,000만원"),
        ("20,000만 명", "20,000만 명"),
        ("거래 3건", "거래 3건"),
    ],
)
def test_format_money_text(src, expected):
    assert format_money_text(src) == expected
