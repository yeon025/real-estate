"""외부 API 원본 응답(XML/JSON)을 DB 테이블 컬럼에 맞는 dict로 정규화한다.
여기서 쓰는 필드 이름은 전부 backend/README.md에 기록된, 실제로 호출해 받은 응답에서 그대로 가져온 것이다.
확인되지 않은 필드는 추가하지 않는다.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass


@dataclass
class ParsedBatch:
    result_code: str | None
    result_msg: str | None
    total_count: int | None
    items: list[dict[str, str]]


def parse_molit_xml(raw_text: str) -> ParsedBatch:
    """RTMSDataSvcAptTrade / RTMSDataSvcAptRent 공통 XML 봉투를 파싱한다."""
    root = ET.fromstring(raw_text)
    header = root.find("header")
    body = root.find("body")

    result_code = header.findtext("resultCode") if header is not None else None
    result_msg = header.findtext("resultMsg") if header is not None else None

    items: list[dict[str, str]] = []
    total_count = None
    if body is not None:
        items_el = body.find("items")
        if items_el is not None:
            for item_el in items_el.findall("item"):
                items.append({child.tag: (child.text or "").strip() for child in item_el})
        total_count_text = body.findtext("totalCount")
        if total_count_text is not None and total_count_text.strip().isdigit():
            total_count = int(total_count_text)

    return ParsedBatch(result_code=result_code, result_msg=result_msg, total_count=total_count, items=items)


def _parse_int(value) -> int | None:
    """XML(RTMSDataSvc*)은 전부 문자열로, JSON(AptBasisInfoServiceV5 등)은 숫자 그대로 준다 -
    둘 다 들어올 수 있으므로 문자열이 아닌 값도 처리한다."""
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    cleaned = str(value).replace(",", "").strip()
    if not cleaned or not cleaned.lstrip("-").isdigit():
        return None
    return int(cleaned)


def _parse_float(value) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    cleaned = str(value).strip()
    try:
        return float(cleaned)
    except ValueError:
        return None


# 공식 API가 같은 거래를 자릿수가 밀린 값(예: 138750.3㎡)으로 중복 제공하는 경우가 실제로 관찰됨.
# exclu_use_ar는 numeric(7,2)라 이 값이 그대로 들어가면 apply()의 insert 전체가 실패하므로,
# 전용면적으로 있을 수 없는 값은 여기서 걸러 반영 대상에서 제외한다.
_MAX_EXCLU_USE_AR = 1000.0


def _parse_exclu_use_ar(raw: dict[str, str]) -> tuple[float | None, str | None]:
    area = _parse_float(raw.get("excluUseAr"))
    if area is not None and (area <= 0 or area >= _MAX_EXCLU_USE_AR):
        return None, f"excluUseAr='{raw.get('excluUseAr')}'"
    return area, None


# floor는 거래 테이블의 자연키(PK)에 포함되어 NULL을 허용할 수 없다 - 공식 API가 층수를
# 안 주거나(지하/필로티 등 표기 문제) 말이 안 되는 값을 주면 insert 전체가 실패하므로, 여기서
# 미리 걸러 반영 대상에서 제외한다. 실제 데이터는 -1(지하1층)~68층 범위라 여유를 크게 둔다.
_MIN_FLOOR = -10
_MAX_FLOOR = 200


def _parse_floor(raw: dict[str, str]) -> tuple[int | None, str | None]:
    floor = _parse_int(raw.get("floor"))
    if floor is None or floor < _MIN_FLOOR or floor > _MAX_FLOOR:
        return None, f"floor='{raw.get('floor')}'"
    return floor, None


def normalize_sale_item(raw: dict[str, str]) -> tuple[dict | None, str | None]:
    """성공하면 (정규화된 dict, None), 실패하면 (None, 실패 사유)."""
    required = ["aptNm", "sggCd", "dealYear", "dealMonth", "dealDay", "dealAmount"]
    missing = [f for f in required if not raw.get(f)]
    if missing:
        context = raw.get("aptNm") or raw.get("sggCd") or "식별 불가"
        return None, f"{context}: 필수 항목 없음 - {', '.join(missing)}"

    deal_amount = _parse_int(raw["dealAmount"])
    deal_year = _parse_int(raw["dealYear"])
    deal_month = _parse_int(raw["dealMonth"])
    deal_day = _parse_int(raw["dealDay"])
    bad = [f"{f}='{raw[f]}'" for f, v in (("dealAmount", deal_amount), ("dealYear", deal_year), ("dealMonth", deal_month), ("dealDay", deal_day)) if v is None]
    if bad:
        return None, f"{raw['aptNm']}({raw['sggCd']}): 숫자로 변환할 수 없는 값 - {', '.join(bad)}"

    exclu_use_ar, area_error = _parse_exclu_use_ar(raw)
    if area_error:
        return None, f"{raw['aptNm']}({raw['sggCd']}): 비정상적인 전용면적 값 - {area_error}"

    floor, floor_error = _parse_floor(raw)
    if floor_error:
        return None, f"{raw['aptNm']}({raw['sggCd']}): 비정상적인 층 값 - {floor_error}"

    return {
        "apt_nm": raw["aptNm"],
        "sgg_cd": raw["sggCd"],
        "umd_nm": raw.get("umdNm") or None,
        "jibun": raw.get("jibun") or None,
        "build_year": _parse_int(raw.get("buildYear")),
        "exclu_use_ar": exclu_use_ar,
        "floor": floor,
        "deal_year": deal_year,
        "deal_month": deal_month,
        "deal_day": deal_day,
        "deal_amount": deal_amount,
        "dealing_gbn": raw.get("dealingGbn") or None,
        "cdeal_type": raw.get("cdealType") or None,
        "cdeal_day": raw.get("cdealDay") or None,
    }, None


def normalize_rent_item(raw: dict[str, str]) -> tuple[dict | None, str | None]:
    required = ["aptNm", "sggCd", "dealYear", "dealMonth", "dealDay", "deposit"]
    missing = [f for f in required if not raw.get(f)]
    if missing:
        context = raw.get("aptNm") or raw.get("sggCd") or "식별 불가"
        return None, f"{context}: 필수 항목 없음 - {', '.join(missing)}"

    deposit = _parse_int(raw["deposit"])
    monthly_rent = _parse_int(raw.get("monthlyRent")) or 0
    deal_year = _parse_int(raw["dealYear"])
    deal_month = _parse_int(raw["dealMonth"])
    deal_day = _parse_int(raw["dealDay"])
    bad = [f"{f}='{raw[f]}'" for f, v in (("deposit", deposit), ("dealYear", deal_year), ("dealMonth", deal_month), ("dealDay", deal_day)) if v is None]
    if bad:
        return None, f"{raw['aptNm']}({raw['sggCd']}): 숫자로 변환할 수 없는 값 - {', '.join(bad)}"

    exclu_use_ar, area_error = _parse_exclu_use_ar(raw)
    if area_error:
        return None, f"{raw['aptNm']}({raw['sggCd']}): 비정상적인 전용면적 값 - {area_error}"

    floor, floor_error = _parse_floor(raw)
    if floor_error:
        return None, f"{raw['aptNm']}({raw['sggCd']}): 비정상적인 층 값 - {floor_error}"

    return {
        "apt_seq": raw.get("aptSeq") or None,
        "apt_nm": raw["aptNm"],
        "sgg_cd": raw["sggCd"],
        "umd_nm": raw.get("umdNm") or None,
        "jibun": raw.get("jibun") or None,
        "build_year": _parse_int(raw.get("buildYear")),
        "exclu_use_ar": exclu_use_ar,
        "floor": floor,
        "deal_year": deal_year,
        "deal_month": deal_month,
        "deal_day": deal_day,
        "deposit": deposit,
        "monthly_rent": monthly_rent,
        "contract_type": raw.get("contractType") or None,
        "contract_term": raw.get("contractTerm") or None,
    }, None


def normalize_complex_list_item(raw: dict) -> tuple[dict | None, str | None]:
    """AptListService4(JSON) item -> complexes row 후보."""
    if not raw.get("kaptCode") or not raw.get("kaptName"):
        missing = [f for f in ("kaptCode", "kaptName") if not raw.get(f)]
        context = raw.get("kaptName") or raw.get("kaptCode") or "식별 불가"
        return None, f"{context}: 필수 항목 없음 - {', '.join(missing)}"
    bjd_code = raw.get("bjdCode")
    return {
        "kapt_code": raw["kaptCode"],
        "name": raw["kaptName"],
        "bjd_code": bjd_code,
        "sigungu_code": bjd_code[:5] if bjd_code and len(bjd_code) >= 5 else None,
    }, None


def _parse_date(value: str | None) -> str | None:
    """YYYYMMDD -> YYYY-MM-DD. 형식이 아니면 None."""
    if not value or not value.isdigit() or len(value) != 8:
        return None
    return f"{value[0:4]}-{value[4:6]}-{value[6:8]}"


def _strip_name_suffix(address: str | None, name: str | None) -> str | None:
    """kaptAddr/doroJuso는 끝에 단지명이 중복으로 붙어 온다 (예: '...둔촌동 630 둔촌푸르지오').
    단지명 표시는 이미 별도 필드(name)로 하므로 주소 끝에서 제거한다."""
    if not address or not name:
        return address
    stripped = address.rstrip()
    suffix = f" {name}"
    if stripped.endswith(suffix):
        return stripped[: -len(suffix)].rstrip()
    return address


def normalize_complex_info(raw: dict) -> tuple[dict | None, str | None]:
    """AptBasisInfoServiceV5(getAphusBassInfoV5, JSON) item -> complexes row 후보."""
    if not raw.get("kaptCode"):
        context = raw.get("kaptName") or "식별 불가"
        return None, f"{context}: 필수 항목 없음 - kaptCode"

    name = raw.get("kaptName") or raw["kaptCode"]
    return {
        "kapt_code": raw["kaptCode"],
        "name": name,
        "address": _strip_name_suffix(raw.get("kaptAddr") or None, name),
        "road_address": _strip_name_suffix(raw.get("doroJuso") or None, name),
        "households": _parse_int(raw.get("kaptdaCnt")),
        "built_date": _parse_date(raw.get("kaptUsedate")),
        "sale_type": raw.get("codeSaleNm") or None,
        "bjd_code": raw.get("bjdCode") or None,
        "sigungu_code": (raw["bjdCode"][:5] if raw.get("bjdCode") and len(raw["bjdCode"]) >= 5 else None),
    }, None


def normalize_official_price_item(raw: dict) -> tuple[dict | None, str | None]:
    """브이월드 getApartHousingPriceAttr(JSON) field 항목 -> official_prices row 후보.
    pblntfPc(공시가격)는 원 단위로 와서 시스템 전체 관례(만원)에 맞춰 변환해서 저장한다."""
    required = ["pnu", "aphusNm", "stdrYear", "pblntfPc"]
    missing = [f for f in required if raw.get(f) in (None, "")]
    if missing:
        context = raw.get("aphusNm") or raw.get("pnu") or "식별 불가"
        return None, f"{context}: 필수 항목 없음 - {', '.join(missing)}"

    stdr_year = _parse_int(raw["stdrYear"])
    public_price_won = _parse_int(raw["pblntfPc"])
    bad = [f"{f}='{raw[f]}'" for f, v in (("stdrYear", stdr_year), ("pblntfPc", public_price_won)) if v is None]
    if bad:
        return None, f"{raw['aphusNm']}({raw['pnu']}): 숫자로 변환할 수 없는 값 - {', '.join(bad)}"

    return {
        "pnu": raw["pnu"],
        "ld_code": raw.get("ldCode") or None,
        "apt_nm": raw["aphusNm"],
        "dong_nm": raw.get("dongNm") or "",
        "ho_nm": raw.get("hoNm") or "",
        "floor_nm": raw.get("floorNm") or None,
        "exclu_use_ar": _parse_float(raw.get("prvuseAr")),
        "stdr_year": stdr_year,
        "public_price": round(public_price_won / 10000),
    }, None
