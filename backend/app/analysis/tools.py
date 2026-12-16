"""LangChain Tool 정의. LLM에게는 '이름 + 설명 + 인자 스키마'만 보이고, 실제 실행은 이 모듈이 묶어 둔
백엔드 함수(내부 DB 조회/외부 API 호출)가 한다. 지표 코드·SQL 같은 것은 LLM이 지정할 수 없다."""

from typing import Literal

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from app.analysis import external_tools, internal_data
from app.analysis.internal_data import AnalysisContext

DATE_HELP = "YYYY, YYYY-MM 또는 YYYY-MM-DD"

# Tool별로 한 번 실행할 때 쓸 수 있는 외부 API 호출 수(상한). 호출 전에 예약해서 전체 한도를 코드로 강제한다.
EXTERNAL_API_COST = {
    "search_news": external_tools.NEWS_PAGES,
    "search_policy": 18,  # 국토부 게시판 목록(최대 3)+상세(최대 5) + 정책뉴스 3일 창(최대 10)의 상한. 웹 검색 보조는 정책뉴스를 못 쓸 때만
    "get_economic_data": 1,
    "get_official_price": 2,
}
INTERNAL_TOOLS = {"get_sale_data", "get_rent_data", "get_price_statistics", "get_official_price", "analyze_purchase"}
EXTERNAL_TOOLS = {"search_news", "search_policy", "get_economic_data"}


class GetSaleDataArgs(BaseModel):
    date_from: str = Field(description=f"조회 시작일 ({DATE_HELP})")
    date_to: str = Field(description=f"조회 종료일 ({DATE_HELP})")
    area: float | None = Field(default=None, description="전용면적(㎡). 시스템 프롬프트의 보유 면적 목록 값과 정확히 일치해야 함. 생략하면 전체 면적")


class GetRentDataArgs(BaseModel):
    rent_type: Literal["전세", "월세"]
    date_from: str = Field(description=f"조회 시작일 ({DATE_HELP})")
    date_to: str = Field(description=f"조회 종료일 ({DATE_HELP})")
    area: float | None = Field(default=None, description="전용면적(㎡). 생략하면 전체 면적")


class GetOfficialPriceArgs(BaseModel):
    dong: str | None = Field(default=None, description="동 (예: '101'). 모르면 생략")
    ho: str | None = Field(default=None, description="호 (예: '1203'). 모르면 생략")


class GetPriceStatisticsArgs(BaseModel):
    deal_type: Literal["매매", "전세", "월세"]
    date_from: str = Field(description=f"분석 기간 시작 ({DATE_HELP})")
    date_to: str = Field(description=f"분석 기간 종료 ({DATE_HELP})")
    area: float | None = Field(default=None, description="전용면적(㎡). 생략하면 전체 면적")


class AnalyzePurchaseArgs(BaseModel):
    purchase_date: str = Field(description="매수(계약)일 YYYY-MM-DD. 사용자가 말한 날짜 그대로(예: 2023.06.28 -> 2023-06-28)")
    price: int = Field(ge=1000, description="매수가, 만원 단위 정수. 예: 11억 7,800만원 -> 117800, 8억 5천만원 -> 85000")
    area: float = Field(description="전용면적(㎡). 시스템 프롬프트의 보유 면적 목록 값과 정확히 일치해야 함")
    floor: int | None = Field(default=None, description="매수한 층. 사용자가 말한 경우에만. 모르면 생략(추측 금지)")
    jeonse_deposit: int | None = Field(
        default=None, description="전세를 끼고 샀다면 승계한 전세보증금, 만원 단위 정수. 예: 6억 2,000만원 -> 62000. 사용자가 말한 경우에만"
    )
    extra_costs: int | None = Field(
        default=None, description="취득세·중개보수 등 사용자가 직접 알려준 추가 비용 합계, 만원 단위. 사용자가 말하지 않았으면 반드시 생략"
    )
    as_of: str | None = Field(default=None, description="평가 기준일 YYYY-MM-DD. 생략하면 오늘")


class SearchNewsArgs(BaseModel):
    query: str = Field(description="검색어 (2~100자). 단지명/지역명/시장 키워드를 조합. 예: '송파 헬리오시티 매매가 상승'")
    date_from: str | None = Field(default=None, description=f"기사 시작일 ({DATE_HELP}). 생략하면 기간 제한 없음")
    date_to: str | None = Field(default=None, description=f"기사 종료일 ({DATE_HELP})")
    max_results: int = Field(default=5, ge=1, le=10)


class SearchPolicyArgs(BaseModel):
    query: str = Field(description="정책 검색어 (2~100자). 핵심 단어 위주로. 예: '공공주택 복합지구', '주택담보대출 규제', '토지거래허가구역'")
    date_from: str | None = Field(default=None, description=f"발표일 시작 ({DATE_HELP}). 생략하면 최근 12개월")
    date_to: str | None = Field(default=None, description=f"발표일 종료 ({DATE_HELP})")
    policy_field: Literal["전체", "주택토지", "국토도시", "건설", "교통물류", "도로철도", "항공", "모빌리티자동차", "일반"] = Field(
        default="주택토지", description="국토교통부 보도자료 분야. 부동산 정책은 보통 '주택토지'"
    )
    organization: str | None = Field(
        default=None, description="발표 기관 필터 (예: '금융위원회'). 국토교통부 외 기관(대출 규제 등)은 여기에 기관명을 넣는다. 생략하면 국토교통부 우선"
    )
    around_date: str | None = Field(
        default=None,
        description=f"({DATE_HELP}) 특정 시점 전후 30일의 정책 기사를 전 부처 범위로 확인한다. 가격이 크게 변한 시기를 찾았을 때 그 날짜를 넣는다. "
        "기간(date_from/date_to)이 30일을 넘으면 전 부처 기사 검색은 이 값이 있을 때만 수행된다",
    )
    max_results: int = Field(default=5, ge=1, le=5)


class GetEconomicDataArgs(BaseModel):
    indicator: Literal["base_rate", "mortgage_rate"] = Field(
        description="base_rate=한국은행 기준금리, mortgage_rate=예금은행 주택담보대출 금리(신규취급액 기준)"
    )
    date_from: str = Field(description=f"조회 시작 ({DATE_HELP})")
    date_to: str = Field(description=f"조회 종료 ({DATE_HELP})")


def build_tools(ctx: AnalysisContext) -> list[StructuredTool]:
    async def get_sale_data(date_from: str, date_to: str, area: float | None = None) -> dict:
        return await internal_data.get_sale_data(ctx, date_from, date_to, area)

    async def get_rent_data(rent_type: str, date_from: str, date_to: str, area: float | None = None) -> dict:
        return await internal_data.get_rent_data(ctx, rent_type, date_from, date_to, area)

    async def get_official_price(dong: str | None = None, ho: str | None = None) -> dict:
        return await internal_data.get_official_price(ctx, dong, ho)

    async def search_policy(
        query: str,
        date_from: str | None = None,
        date_to: str | None = None,
        policy_field: str = "주택토지",
        organization: str | None = None,
        max_results: int = 5,
        around_date: str | None = None,
    ) -> dict:
        # 적용 지역 판단은 LLM이 넘긴 지역명이 아니라 실제 단지 주소로 한다.
        return await external_tools.search_policy(
            query, date_from, date_to, policy_field, organization, max_results, around_date, complex_address=ctx.complex.address
        )

    async def analyze_purchase(
        purchase_date: str,
        price: int,
        area: float,
        floor: int | None = None,
        jeonse_deposit: int | None = None,
        extra_costs: int | None = None,
        as_of: str | None = None,
    ) -> dict:
        return await internal_data.analyze_purchase(ctx, purchase_date, price, area, floor, jeonse_deposit, extra_costs, as_of)

    async def get_price_statistics(deal_type: str, date_from: str, date_to: str, area: float | None = None) -> dict:
        return await internal_data.get_price_statistics(ctx, deal_type, date_from, date_to, area)

    return [
        StructuredTool.from_function(
            coroutine=get_sale_data,
            name="get_sale_data",
            description=(
                "이 단지의 매매 실거래 데이터(내부 DB)를 기간별로 조회한다. 월별 거래량/평균/중위/최소/최대, 전용면적별 요약, "
                "최근 거래 목록을 돌려준다. 가격이 언제 얼마나 변했는지, 거래량이 어땠는지 알고 싶을 때 사용."
            ),
            args_schema=GetSaleDataArgs,
        ),
        StructuredTool.from_function(
            coroutine=get_rent_data,
            name="get_rent_data",
            description=(
                "이 단지의 전세 또는 월세 실거래 데이터(내부 DB)를 기간별로 조회한다. 보증금(월세는 월세금 포함)의 월별 통계와 "
                "거래량을 돌려준다."
            ),
            args_schema=GetRentDataArgs,
        ),
        StructuredTool.from_function(
            coroutine=get_official_price,
            name="get_official_price",
            description=(
                "공동주택 공시가격의 연도별 변화와 변동률(브이월드). 공시가격은 동/호 단위 값이라 동/호가 필요하며, "
                "없으면 사용자가 저장한 선호 동/호를 쓰고 그것도 없으면 선택 가능한 동/호 예시를 돌려준다."
            ),
            args_schema=GetOfficialPriceArgs,
        ),
        StructuredTool.from_function(
            coroutine=analyze_purchase,
            name="analyze_purchase",
            description=(
                "사용자가 '언제 얼마에 샀는데 잘한 선택인지/수익이 얼마인지/적정가였는지'를 물을 때 쓰는 매수 평가 도구(내부 DB만 사용). "
                "매수 시점 전후 같은 면적 거래와 비교한 가격 적정성(층 구간 비교 포함), 매수 후 월별 가격·거래량 추세, 전세·월세 변화, "
                "투자금 대비 수익률, 낙폭·전세보증금 반환 위험 지표, 가격이 크게 움직인 구간(price_moves), 같은 구(區)의 비슷한 면적 대비 비교를 "
                "한 번에 계산해 돌려준다. 모든 수치는 코드로 계산된 값이며 그대로 인용한다. "
                "인자는 사용자가 말한 값만 넣고(억·만원은 만원 단위 정수), 층·전세보증금·추가 비용을 말하지 않았다면 생략한다(추측 금지). "
                "이 도구를 부르는 같은 라운드에 get_economic_data(base_rate, mortgage_rate)를 매수 1년 전부터 현재까지로 함께 호출해 금리 환경을 확인한다. "
                "결과의 answer_guide를 따라 답변한다."
            ),
            args_schema=AnalyzePurchaseArgs,
        ),
        StructuredTool.from_function(
            coroutine=get_price_statistics,
            name="get_price_statistics",
            description=(
                "지정 기간과 '같은 길이의 직전 기간'을 비교한 통계(거래량/평균/중위 변동률). 매매·전세는 전세가율(%)도 계산한다. "
                "'작년보다 거래량이 줄었나', '전년 대비 얼마나 올랐나' 같은 비교 질문에 사용."
            ),
            args_schema=GetPriceStatisticsArgs,
        ),
        StructuredTool.from_function(
            coroutine=external_tools.search_news,
            name="search_news",
            description=(
                "네이버 뉴스에서 기사를 검색한다(제목/날짜/URL/요약). 가격 변동 시기의 시장 상황을 살펴볼 때 사용. "
                "기사가 같은 시기에 있었다는 사실만으로 가격 변동의 원인이라고 단정할 수 없다. 결과가 부족하면 검색어/기간을 바꿔 다시 호출할 수 있다."
            ),
            args_schema=SearchNewsArgs,
        ),
        StructuredTool.from_function(
            coroutine=search_policy,
            name="search_policy",
            description=(
                "정부 공식 정책 자료를 검색한다(국토교통부 보도자료 게시판 + 정책브리핑 정책뉴스 전 부처 기사). 언론 기사는 포함되지 않는다(그건 search_news). "
                "항목마다 announced_at(발표일)과 effective_at(시행일)을 구분하며, 확인하지 못한 값은 null이다. "
                "region_match로 이 단지 지역에 적용되는지(matched/not_matched/unknown)를 알려준다. 대출 규제 등 금융 정책은 organization='금융위원회' 등으로 지정하고, "
                "가격이 급변한 시점을 알면 around_date로 그 전후 30일의 정책을 확인한다."
            ),
            args_schema=SearchPolicyArgs,
        ),
        StructuredTool.from_function(
            coroutine=external_tools.get_economic_data,
            name="get_economic_data",
            description="한국은행 ECOS의 경제 지표(기준금리, 주택담보대출 금리)를 월별로 조회하고 직전 같은 길이 기간과 비교한다.",
            args_schema=GetEconomicDataArgs,
        ),
    ]
