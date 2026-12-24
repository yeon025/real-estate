from datetime import date

from app.collection.matching import match_complex_id

from .conftest import make_complex


async def test_match_complex_id_trusts_address_when_build_year_matches(db_session):
    await make_complex(
        db_session,
        kapt_code="MT_NEW",
        name="고덕그라시움",
        sigungu_code="99998",
        address="서울특별시 강동구 고덕동 693",
        built_date=date(2017, 2, 1),
    )

    kapt_code = await match_complex_id(
        db_session, sgg_cd="99998", apt_nm="고덕그라시움", umd_nm="고덕동", jibun="693", build_year=2016
    )
    assert kapt_code == "MT_NEW"


async def test_match_complex_id_rejects_stale_address_when_build_year_gap_too_large(db_session):
    # K-apt가 철거된 구단지의 옛 지번을 신축 단지 주소로 등록한 상황을 재현한다.
    await make_complex(
        db_session,
        kapt_code="MT_NEW",
        name="고덕그라시움",
        sigungu_code="99998",
        address="서울특별시 강동구 고덕동 212",  # 철거된 고덕주공2단지의 옛 지번
        built_date=date(2017, 2, 1),
    )

    kapt_code = await match_complex_id(
        db_session,
        sgg_cd="99998",
        apt_nm="고덕주공2단지",
        umd_nm="고덕동",
        jibun="212",
        build_year=1986,  # 신축 단지 준공연도와 31년 차이
    )
    assert kapt_code is None  # 이름도 달라 이름 매칭으로도 걸리지 않는다


async def test_match_complex_id_trusts_address_when_build_year_missing(db_session):
    await make_complex(
        db_session,
        kapt_code="MT_NEW",
        name="고덕그라시움",
        sigungu_code="99998",
        address="서울특별시 강동구 고덕동 212",
        built_date=date(2017, 2, 1),
    )

    kapt_code = await match_complex_id(
        db_session, sgg_cd="99998", apt_nm="고덕주공2단지", umd_nm="고덕동", jibun="212", build_year=None
    )
    assert kapt_code == "MT_NEW"  # build_year 정보가 없으면 기존처럼 주소 매칭을 신뢰한다
