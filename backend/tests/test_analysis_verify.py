from app.analysis.verify import money_values, percent_values, verify_numbers


def test_money_and_percent_parsing():
    assert [v for _, v in money_values("11억 7,800만원과 6억 2,000만 원, 12억원, 9,500만원")] == [117800, 62000, 120000, 9500]
    assert [v for _, v in percent_values("+54.9%와 52.6 %")] == [54.9, 52.6]


def test_verified_values_pass_and_unknown_values_warn():
    tool = [{"performance": {"reference_price": 182500.0, "roi_pct": 115.9}, "inputs": {"price_text": "11억 7,800만원"}}]
    ok = verify_numbers(["현재 추정가는 18억 2,500만원이고 수익률은 약 116%입니다. 매수가 11억 7,800만원"], tool, "질문")
    assert ok == []
    bad = verify_numbers(["가격은 1억 7,000만원~1억 9,000만원대이며 상승률은 80%입니다."], tool, "질문")
    assert len(bad) == 1 and "1억 7,000만원" in bad[0] and "80%" in bad[0]


def test_numbers_from_question_are_accepted():
    assert verify_numbers(["전세 6억 2,000만원을 끼고 샀습니다."], [], "전세 6억 2,000만원 끼고 샀어") == []
