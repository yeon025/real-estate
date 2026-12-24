"""순수 단위 테스트 - DB도 네트워크도 안 쓴다. 실제로 받았던 응답 샘플 그대로 사용."""

from app.collection.parsing import (
    normalize_complex_info,
    normalize_complex_list_item,
    normalize_rent_item,
    normalize_sale_item,
    parse_molit_xml,
)

SALE_XML = """<?xml version="1.0" encoding="utf-8" standalone="yes"?><response><header><resultCode>000</resultCode><resultMsg>OK</resultMsg></header><body><items><item><aptDong>103</aptDong><aptNm>도곡렉슬</aptNm><buildYear>2006</buildYear><buyerGbn>개인</buyerGbn><cdealDay> </cdealDay><cdealType> </cdealType><dealAmount>215,000</dealAmount><dealDay>28</dealDay><dealMonth>9</dealMonth><dealYear>2024</dealYear><dealingGbn>중개거래</dealingGbn><estateAgentSggNm>서울 강남구</estateAgentSggNm><excluUseAr>59.9772</excluUseAr><floor>18</floor><jibun>527</jibun><landLeaseholdGbn>N</landLeaseholdGbn><rgstDate>25.02.24</rgstDate><sggCd>11680</sggCd><slerGbn>개인</slerGbn><umdNm>도곡동</umdNm></item></items><numOfRows>10</numOfRows><pageNo>1</pageNo><totalCount>224</totalCount></body></response>"""

RENT_XML = """<?xml version="1.0" encoding="utf-8" standalone="yes"?><response><header><resultCode>000</resultCode><resultMsg>OK</resultMsg></header><body><items><item><aptNm>현대8차(성수현대:91~95동)</aptNm><aptSeq>11680-422</aptSeq><buildYear>1980</buildYear><contractTerm> </contractTerm><contractType> </contractType><dealDay>12</dealDay><dealMonth>9</dealMonth><dealYear>2024</dealYear><deposit>50,000</deposit><excluUseAr>107.64</excluUseAr><floor>3</floor><jibun>481</jibun><monthlyRent>110</monthlyRent><sggCd>11680</sggCd><umdNm>압구정동</umdNm></item></items><numOfRows>5</numOfRows><pageNo>1</pageNo><totalCount>1311</totalCount></body></response>"""

ERROR_XML = """<?xml version="1.0" encoding="UTF-8"?><OpenAPI_ServiceResponse><cmmMsgHeader><errMsg>NO_OPENAPI_SERVICE_ERROR</errMsg><returnAuthMsg>해당 오픈API 서비스가 없거나 폐기됨</returnAuthMsg><returnReasonCode>12</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>"""


def test_parse_molit_xml_sale():
    batch = parse_molit_xml(SALE_XML)
    assert batch.result_code == "000"
    assert batch.total_count == 224
    assert len(batch.items) == 1
    assert batch.items[0]["aptNm"] == "도곡렉슬"
    assert batch.items[0]["dealAmount"] == "215,000"


def test_parse_molit_xml_error_envelope_has_no_header_matching_result_code():
    # 공식 에러 응답(NO_OPENAPI_SERVICE_ERROR)은 <header>/<body> 구조가 아예 다르다 -
    # 우리 파서는 이 경우 header/body를 못 찾고 빈 배치를 반환해야 한다(예외가 아니라).
    batch = parse_molit_xml(ERROR_XML)
    assert batch.result_code is None
    assert batch.items == []


def test_normalize_sale_item_success():
    batch = parse_molit_xml(SALE_XML)
    normalized, reason = normalize_sale_item(batch.items[0])
    assert reason is None
    assert normalized["apt_nm"] == "도곡렉슬"
    assert normalized["sgg_cd"] == "11680"
    assert normalized["umd_nm"] == "도곡동"
    assert normalized["deal_amount"] == 215000  # "215,000" -> 215000 정수
    assert normalized["exclu_use_ar"] == 59.9772
    assert normalized["deal_year"] == 2024
    assert normalized["floor"] == 18


def test_normalize_sale_item_missing_required_field():
    normalized, reason = normalize_sale_item({"aptNm": "테스트"})  # sggCd 등 누락
    assert normalized is None
    assert "필수 항목 없음" in reason
    assert "테스트" in reason  # 어떤 항목인지 식별 가능해야 함


def test_normalize_rent_item_success_wolse():
    batch = parse_molit_xml(RENT_XML)
    normalized, reason = normalize_rent_item(batch.items[0])
    assert reason is None
    assert normalized["apt_seq"] == "11680-422"
    assert normalized["deposit"] == 50000
    assert normalized["monthly_rent"] == 110  # 월세 > 0


def test_normalize_rent_item_jeonse_has_zero_monthly_rent_when_missing():
    raw = {
        "aptNm": "A", "sggCd": "11680", "floor": "3",
        "dealYear": "2024", "dealMonth": "9", "dealDay": "1", "deposit": "80,000",
    }
    normalized, reason = normalize_rent_item(raw)
    assert reason is None
    assert normalized["monthly_rent"] == 0  # monthlyRent 필드 자체가 없으면 전세로 취급


def test_normalize_complex_list_item():
    raw = {"kaptCode": "A10019883", "kaptName": "역삼동월드메르디앙아파트", "bjdCode": "1168010100"}
    normalized, reason = normalize_complex_list_item(raw)
    assert reason is None
    assert normalized["kapt_code"] == "A10019883"
    assert normalized["sigungu_code"] == "11680"


def test_normalize_complex_info_basic():
    raw = {
        "kaptCode": "A10027875",
        "kaptName": "괴정 경성스마트W아파트",
        "kaptAddr": "부산광역시 사하구 괴정동 258",
        "doroJuso": "부산광역시 사하구 낙동대로 180",
        "kaptdaCnt": "182",
        "kaptUsedate": "20150806",
        "bjdCode": "2638010100",
    }
    normalized, reason = normalize_complex_info(raw)
    assert reason is None
    assert normalized["households"] == 182
    assert normalized["built_date"] == "2015-08-06"
    assert normalized["sigungu_code"] == "26380"
