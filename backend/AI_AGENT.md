# AI 분석 에이전트 동작 정리

`POST /api/analysis`가 자연어 질문을 받아 답변을 만들어 돌려주는 과정과, 각 Tool의 역할·사용 상황을 정리한 문서다.
코드는 [app/analysis/](app/analysis/)에 있다.

## 1. 한눈에 보기

- 선택한 **단지 1개**에 대한 질문에, Tool로 수집한 자료**만** 근거로 답한다.
- LangChain은 모델 연결과 Tool 정의에만 쓰고, **LangGraph는 쓰지 않는다**. Tool calling 반복 루프는 [agent.py](app/analysis/agent.py)의 `AnalysisAgent.run()`이 직접 돈다. 자세한 구성은 아래 "1-1. Tool calling과 LangChain" 참고.
- **LLM이 하는 일**: 어떤 Tool을 어떤 인자로 부를지 고르고, 결과를 읽어 최종 답변 문장을 쓴다.
- **코드가 하는 일**: 모든 수치 계산, 호출 횟수·시간 한도 강제, 출처 ID 부여, 수치 검증, 리포트 블록 생성, 필수 자료 보충 조회.
- 분석 결과와 외부 검색 결과는 DB에 저장하지 않는다. API 키는 환경변수로만 받는다.

| 항목 | 값 |
|---|---|
| LLM | Gemini (`LLM_MODEL`), 일시 장애 시 `LLM_FALLBACK_MODEL`로 전환 |
| 최종 답변 | `with_structured_output(FinalAnswer)` |
| 관련 설정 | [config.py](app/config.py)의 `LLM_*`, `AGENT_*`, `NAVER_*`, `ECOS_API_KEY` |

### 1-1. Tool calling과 LangChain

**Tool calling (있음)** - 모델이 Tool 호출을 "요청"하고, 백엔드가 실행해 결과를 돌려주는 방식이다. 직접 구현한 `while` 반복문이다.

| 단계 | 코드 | 설명 |
|---|---|---|
| Tool 목록 전달 | `llm.bind_tools(tools)` ([agent.py](app/analysis/agent.py) `run()`) | 이름·설명·인자 스키마만 모델에 알려준다. |
| 호출 요청 수신 | `AIMessage.tool_calls` | 모델이 부를 Tool과 인자. 없으면 루프 종료. |
| 실행 | `AnalysisAgent._execute()` | 인자 검증, 중복 차단, 횟수·API 예산·시간 한도 확인 후 실행한다. 한도는 프롬프트가 아니라 코드가 강제한다(5장). |
| 결과 반환 | `ToolMessage` | 출처 ID를 붙인 결과를 대화에 추가해 모델에 돌려준다. |
| 최종 답변 | `llm.with_structured_output(FinalAnswer)` | 정해진 스키마(`summary`, `detail`, `confirmed_facts`, `possible_causes`, `unverified`, `clarification_question`, `verdict`)로 받는다. |
| 보충 | [supplement.py](app/analysis/supplement.py) | 모델이 빠뜨린 필수 Tool을 코드가 대신 호출한다(7장). |

**LangChain (있음, 일부만 사용)** - 의존성은 [requirements.txt](requirements.txt)의 `langchain-core`, `langchain-openai`, `langchain-anthropic`, `langchain-google-genai`다.

| 사용하는 것 | 위치 | 용도 |
|---|---|---|
| `StructuredTool` | [tools.py](app/analysis/tools.py) | Tool 정의(이름, 설명, pydantic 인자 스키마). 실제 실행은 백엔드 함수가 한다. |
| `SystemMessage`, `HumanMessage`, `AIMessage`, `ToolMessage` | [agent.py](app/analysis/agent.py) | 대화 메시지 타입 |
| `bind_tools`, `with_structured_output` | `agent.py`, [llm.py](app/analysis/llm.py) | Tool calling과 구조화된 최종 답변 |
| `ChatOpenAI`, `ChatAnthropic`, `ChatGoogleGenerativeAI` | `llm.py` | `LLM_PROVIDER` 설정으로 제공자 선택. 일시 장애(429·5xx) 시 예비 모델로 전환한다. |

**쓰지 않는 것**
- **LangGraph**: 없다. 상태 그래프, 노드, 체크포인트 없이 `AnalysisAgent.run()`의 반복문 하나가 전체 흐름이다.
- LangChain의 `AgentExecutor`, 체인(LCEL), 메모리, 리트리버, 벡터 저장소도 쓰지 않는다. 대화는 요청마다 새로 시작하며 저장하지 않는다.

## 2. 요청 처리 흐름

질문 하나가 응답이 되기까지 아래 6단계를 순서대로 거친다. 3단계(Tool 선택)는 한도 내에서 반복되는 구간이라 하나로 묶었다. (그림은 GitHub 또는 Mermaid 미리보기를 지원하는 뷰어에서 보인다.)

```mermaid
flowchart LR
    subgraph P1["1~3단계 · 요청 수신 → Tool 선택"]
        direction TB
        A["1. 요청 수신<br/>인증 · 단지 조회 · LLM 준비"] --> B["2. 프롬프트 준비<br/>단지 정보 + DB 보유 현황"]
        B --> C{"3. LLM이<br/>Tool을 고르는가?"}
        C -- "예" --> D["실행<br/>검증 · 중복 차단 · 한도 확인"]
        D --> E["출처 ID 부여<br/>D# N# P# E#"]
        E --> F{"한도 남음?"}
        F -- "남음" --> C
    end

    subgraph P2["4~6단계 · 자료 보충 → 응답"]
        direction TB
        G["4. 필수 자료 보충<br/>코드가 대신 조회"] --> H["5. 최종 답변 생성"]
        H --> I{"Tool 없이 끝났고<br/>되묻지도 않았나?"}
        I -- "예" --> G2["보충 조회 후<br/>답변 재작성"]
        G2 --> J["6. 후처리"]
        I -- "아니오" --> J
        J --> K["출처 검증 → 금액 표기 정리<br/>→ 수치 검증 → 리포트 생성"]
        K --> L["응답 JSON"]
    end

    F -- "소진" --> G
    C -- "아니오 · 되묻기" --> G

    classDef llm fill:#e8f0fe,stroke:#4285f4,color:#111
    classDef code fill:#e6f4ea,stroke:#34a853,color:#111
    class C,H llm
    class A,B,D,E,F,G,G2,I,J,K,L code
```

파란색은 LLM이, 초록색은 코드가 담당하는 단계다.

| 단계 | 하는 일 | 담당 |
|---|---|---|
| **1. 요청 수신** | `POST /api/analysis`로 `complexId`, `question`을 받는다. 로그인 확인 → 단지 조회 → LLM 준비 순으로 처리한다. | [routers/analysis.py](app/routers/analysis.py) |
| **2. 프롬프트 준비** | 시스템 프롬프트에 단지 정보와 내부 DB 보유 현황(매매·전세·월세 기간, 전용면적)을 넣는다. | `agent.py` |
| **3. Tool 선택 루프** | LLM이 부를 Tool을 고르면 코드가 인자 검증 · 중복 차단 · 한도 확인 후 실행한다. 성공한 결과에는 출처 ID(`D#`/`N#`/`P#`/`E#`)를 붙여 LLM에게 돌려준다. Tool 호출 없이 끝내면 루프가 끝난다. 1라운드는 초기 호출(최대 6회), 이후는 추가 조사(최대 3회)다. | LLM + 코드 |
| **4. 필수 자료 보충** | 질문이 분명히 요구하는데 LLM이 빠뜨린 Tool(매매가·전세·금리 등)을 코드가 기본 인자로 대신 조회한다. | [supplement.py](app/analysis/supplement.py) |
| **5. 최종 답변 생성** | 수집한 자료만 보고 `FinalAnswer`를 작성한다. Tool을 하나도 안 쓰고 되묻지도 않았다면, 보충 조회 후 답변을 다시 쓴다. | LLM |
| **6. 후처리 · 응답** | 아래 4가지 후처리를 거쳐 응답을 만든다. | 코드 |

**6단계 후처리**

1. **출처 검증**: 존재하지 않는 `source_id`는 버리고, 근거 없는 사실·원인은 `unverified`로 내린다.
2. **금액 표기 정리**: "85,000만원"을 "8억 5,000만원"으로 바꾼다.
3. **수치 검증**([verify.py](app/analysis/verify.py)): 답변의 금액·%가 Tool 결과나 질문에 없으면 `warnings`에 추가한다(답변을 막지는 않는다).
4. **리포트 생성**([report.py](app/analysis/report.py)): 성공한 Tool 결과를 통계·차트·표·노트 블록으로 만든다.

**응답 JSON 주요 필드**: `summary`, `detail`, `confirmedFacts`, `possibleCauses`, `unverified`, `clarificationQuestion`, `verdict`, `report`, `sources`, `toolsUsed`, `warnings`, `meta`

### 질문이 모호할 때
기간·대상을 도저히 판단할 수 없으면 Tool을 부르지 않고 `clarification_question`으로 되묻는다.
"최근"처럼 합리적으로 정할 수 있으면(최근 = 최근 1년) 기간을 정하고 답변에 그 기간을 밝힌다.

## 3. Tool 목록

Tool은 LLM에게 **이름 + 설명 + 인자 스키마**만 보인다. SQL이나 지표 코드를 LLM이 직접 지정할 수 없다.
정의는 [tools.py](app/analysis/tools.py), 구현은 내부 DB는 [internal_data.py](app/analysis/internal_data.py), 외부는 [external_tools.py](app/analysis/external_tools.py)다.

### 내부 DB Tool (외부 API 호출 없음)

| Tool | 역할 | 이런 질문에 사용 |
|---|---|---|
| `get_sale_data` | 매매 실거래의 월별 거래량·평균·중위·최소·최대, 전용면적별 요약, 최근 거래 목록 | "최근 1년 매매가 어떻게 변했어?", "거래량은?" |
| `get_rent_data` | 전세 또는 월세(`rent_type`)의 월별 보증금(·월세금)과 거래량 통계 | "전세가 추이", "월세 변화" |
| `get_price_statistics` | 지정 기간과 **같은 길이의 직전 기간**을 비교한 거래량·평균·중위 변동률. 매매·전세는 전세가율도 계산 | "작년보다 거래량이 줄었나?", "전년 대비 얼마나 올랐나?" |
| `get_official_price` | 공동주택 공시가격의 연도별 값과 변동률(브이월드). 동/호 필요, 없으면 사용자의 선호 동/호 사용 | "공시가격 변화" |
| `analyze_purchase` | 매수 평가를 한 번에 계산: 매수가 적정성(전후 ±90일 같은 면적 거래·같은 층 구간 비교), 매수 후 가격·거래량·전월세 추세, 투자금 대비 수익률, 낙폭·전세 반환 위험, 가격이 크게 움직인 구간, 같은 구(강동구) 대비 비교 | "2023.06.28에 11억 7,800만원에 샀는데 잘한 선택이야?" |

`analyze_purchase` 인자는 사용자가 말한 값만 넣는다(추측 금지). 층·전세보증금·추가 비용을 말하지 않았으면 생략하며,
추가 비용(취득세 등)은 사용자가 말했을 때만 수익률에 반영한다. 지역 비교는 해당 구까지만 지원한다.

### 외부 자료 Tool

| Tool | 출처 | 역할 | 이런 상황에 사용 |
|---|---|---|---|
| `search_news` | 네이버 검색 API | 뉴스 기사 제목·날짜·URL·요약 | 가격이 움직인 시기의 시장 상황을 볼 때 |
| `search_policy` | 국토교통부 보도자료 + 정책브리핑 정책뉴스(전 부처) | 정부 공식 정책 자료. 발표일(`announced_at`)과 시행일(`effective_at`), 이 단지 지역 적용 여부(`region_match`) 제공. `around_date`를 주면 그 전후 30일 조회 | 대출 규제·공급 대책 등 정책을 확인할 때 |
| `get_economic_data` | 한국은행 ECOS | 기준금리(`base_rate`) 또는 주택담보대출 금리(`mortgage_rate`)의 월별 값과 직전 같은 길이 기간 대비 | 금리 질문, 매수 시점·현재의 금리 환경 확인 |

뉴스와 정책은 **같은 시기에 있었다는 이유만으로 가격 변동의 원인이라고 단정하지 않는다.** 원인은 `possible_causes`로만 쓴다.

## 4. 상황별 Tool 사용 패턴

| 질문 유형 | 보통 호출하는 Tool |
|---|---|
| 매매가·거래량 추이 | `get_sale_data` |
| 전세·월세 추이 | `get_rent_data` |
| 전년 대비·직전 기간 대비 | `get_price_statistics` |
| 금리만 | `get_economic_data` |
| 금리와 가격의 관계 | `get_sale_data` + `get_economic_data` |
| 가격이 오른/내린 이유 | `get_sale_data`로 변동 시점 확인 → 그 시기로 `search_policy`(`around_date`)·`search_news`·`get_economic_data` |
| 정책 영향 | `search_policy`(+ 가격 변동 확인용 `get_sale_data`) |
| 공시가격 | `get_official_price` |
| 과거 매수 평가 | `analyze_purchase` + `get_economic_data`(매수 1년 전~현재, 같은 라운드) → 큰 변동 구간으로 `search_policy`/`search_news` |
| 모호한 질문 | Tool 없이 되묻기 |

질문별 작성 지침(답변 순서, 반드시 밝힐 한계 등)은 **시스템 프롬프트가 아니라 Tool 설명과 Tool 결과의 `answer_guide`** 에 둔다.
`analyze_purchase`와 `search_policy` 결과에 `answer_guide`가 들어 있고, 프롬프트에는 "answer_guide가 있으면 따르라"는 일반 규칙만 있다.
이 구분은 [tests/test_analysis_prompt_lint.py](tests/test_analysis_prompt_lint.py)가 지킨다.

## 5. 코드가 강제하는 한도

프롬프트로 부탁하지 않고 [agent.py](app/analysis/agent.py)에서 막는다.

| 한도 | 값 | 동작 |
|---|---|---|
| 초기 Tool 호출 | 6회 | 첫 라운드 호출 수 상한 |
| 추가 조사 호출 | 3회 | 첫 결과를 본 뒤 더 부를 수 있는 횟수. 소진하면 바로 최종 답변 |
| LLM 호출 | 8회 | 마지막 1회는 최종 답변용으로 남김. 재시도는 산입하지 않음 |
| 외부 API 호출 | 40회 | Tool별 비용(`EXTERNAL_API_COST`)을 실행 전에 예약 |
| Tool 1개 실행 시간 | 20초 | 초과 시 `timeout` |
| 전체 시간 | 120초 | 최종 답변용 25초가 남지 않으면 Tool 호출 중단 |
| 거절된 호출 누적 | 6회 | 잘못된 인자·중복·한도 초과가 쌓이면 더 호출하지 않음 |
| 같은 인자 반복 호출 | 차단 | `skipped_duplicate` |
| Tool 결과 길이 | 15,000자 | LLM에게 줄 때 잘림. 핵심 값은 결과 앞쪽에 둔다 |

Tool 실행 상태: `ok`, `no_data`, `need_unit`, `unavailable`, `error`, `timeout`, `invalid_args`, `skipped_duplicate`, `skipped_limit`.
하나가 실패해도 나머지 자료로 답하고, 실패한 Tool은 `unverified`·`warnings`에 밝힌다. 내부 DB 조회가 모두 실패하면 502 `ANALYSIS_DATA_UNAVAILABLE`.

## 6. 출처와 사실 구분

- 성공한 Tool 결과마다 백엔드가 출처 ID를 붙인다: 내부 DB `D#`, 뉴스 `N#`, 정책 `P#`, 경제지표 `E#`.
- LLM은 이 ID로만 근거를 인용할 수 있다. 만들어 낸 ID는 버려지고(`dropped_claims`), 근거 없는 사실·원인은 `unverified`로 내려간다.
- 답변은 세 갈래로 나뉜다: **확인된 사실**(`confirmedFacts`), **가능한 원인·해석**(`possibleCauses`), **확인할 수 없는 내용**(`unverified`).
- `possibleCauses`(화면의 "분석·해석" 카드)는 질문이 원인·이유를 묻거나 뉴스·정책·금리 같은 Tool 근거로 뒷받침되는 요인이 있을 때만 채운다. 매수 시점 평가나 단순 시세 조회에서는 비워 두며, 비어 있으면 카드가 표시되지 않는다. 이는 프롬프트 지시이므로 코드가 강제하지는 않는다.
- 확정하지 못한 값은 추측하지 않고 `null`/미확인으로 둔다. 투자 권유와 미래 가격 예측은 하지 않는다. 이미 일어난 매수에 대한 회고적 평가만 Tool 결과를 근거로 허용한다.

## 7. 필수 자료 보충 조회

[supplement.py](app/analysis/supplement.py). LLM의 Tool 선택이 기본이지만, 질문이 **분명히** 요구하는 핵심 자료를 빠뜨렸으면 코드가 기본 인자로 대신 조회한다.

- 질문의 키워드로 매매가 / 전세·월세 / 금리 / 매수 질문을 판별한다(단순 키워드 기준이라 분류 오류 가능성이 있다).
- 이미 시도한 Tool(실패 포함)은 다시 부르지 않는다. 가격·임대료 요구는 `get_sale_data`/`get_rent_data` 또는 `analyze_purchase`로만 채워진다.
- 기간은 이미 조회된 Tool의 기간 > 질문에 적힌 연도 > 최근 12개월 순으로 정한다.
- 보충한 Tool은 응답 `meta.supplemented`에 남고, 해당 호출에는 "필수 자료가 누락되어 코드가 보충 조회함" 메모가 붙는다. 추가 조사 한도에는 산입하지 않는다.

## 8. 응답의 리포트(report)

[report.py](app/analysis/report.py). 성공한 Tool 결과를 **공통 블록**으로 바꿔 프론트가 카드·차트·표로 그린다. 질문 하나에 필요한 근거만 보여주는 것이 원칙이다.

- 블록 종류: `stats`(핵심 지표 카드), `chart`(선+막대, 기준선), `table`, `notes`(한계·주의).
- 모든 수치는 Tool 결과에서 가져온 값이다. LLM이 만든 숫자는 들어가지 않고, 어떤 블록을 보일지도 LLM이 아니라 코드가 정한다.

**블록 선택 기준 (근거 종류 기반)**

1. 블록마다 주는 근거 종류(`evidence`)를 태그로 단다: `price_trend`, `rent_trend`, `rate_impact`, `jeonse_gap`, `comparison`, `transaction_detail`, `return_summary`, `risk`.
2. 질문의 논점(`focus_of`)을 코드로 정한다(LLM 호출 없음).
   - `analyze_purchase`가 있으면 `return_summary`, `price_trend`, `risk`, 전세 승계 정보가 있으면 `jeonse_gap`. 이때 보조 Tool(매매·전세 조회)의 태그는 더하지 않는다.
   - 그 외에는 호출된 Tool로 정한다: 매매·가격통계 `price_trend`, 전월세 `rent_trend`, 금리 `rate_impact`, 매매+전세 `jeonse_gap`.
   - 질문 키워드도 더한다: 금리·이자·대출 `rate_impact`, 전세가율·갭 `jeonse_gap`, 지역·주변·비교 `comparison`, 실거래·거래 내역 `transaction_detail`, 추이·추세 `price_trend`.
3. 논점과 맞는 블록을 먼저 고른다. 논점이 아니어도 데이터가 유의하면(`significant`) 보조 근거로 덧붙인다.
   - 전후 거래 표: 매수가가 주변 중위값과 ±3% 이상 차이, 또는 가격 순위가 하위 20% 이하·상위 80% 이상
   - 지역 대비 차트: 지역과 ±3%p 이상 차이
   - 금리·매매가 겹침 차트: 월별 상관계수 절댓값 0.6 이상
   - 면적별 표: 면적이 섞여 있을 때
   - 전세가율 겹침 차트: 전세를 끼고 산 매수 평가일 때
   - 논점이면 이 기준과 상관없이 보여준다.
4. 같은 근거를 같은 형태로 두 번 보이지 않는다(먼저 고른 블록이 차지한다). 예: 매수 이후 추이 차트가 있으면 매매 추이 차트는 만들지 않고, 겹침 차트가 있으면 금리 차트는 만들지 않는다.

**최소 데이터 기준과 개수 제한**
- 추이 차트는 유효한 점이 6개 이상일 때만 만든다(매수 이후 추이는 분기 단위라 4개 이상). 표는 행이 3개 이상일 때만 만든다. 데이터가 적으면 카드의 숫자로 충분하다.
- 차트 최대 3개, 표 최대 2개, 전체 최대 6개 + notes. 넘치면 논점 일치 블록을 먼저, 그다음 표시 순서(`order`) 순으로 남긴다.
- 같은 데이터(`data_key`)로 만든 중복 블록은 하나만 남긴다(커버리지가 넓은 쪽 우선).

**한계**: 논점은 Tool 호출 패턴과 단순 키워드로 정해서 의도를 잘못 잡을 수 있다. 단순 사실 질문이라도 매매 데이터를 조회하면 추이 차트가 붙는다.

## 9. 오류 응답

| 상태 | code | 상황 |
|---|---|---|
| 404 | `COMPLEX_NOT_FOUND` | 단지가 없음 |
| 503 | `LLM_NOT_CONFIGURED` | LLM 제공자·모델·키가 비어 있음 |
| 502 | `LLM_ERROR` | LLM 호출 실패(재시도·예비 모델 전환 후에도) |
| 502 | `ANALYSIS_DATA_UNAVAILABLE` | 필요한 내부 데이터 조회 실패 |
| 504 | `ANALYSIS_TIMEOUT` | 전체 시간 초과 |

LLM의 일시 장애(429·500·502·503·504)는 최대 3회 재시도하고, 예비 모델이 있으면 그쪽으로 전환한다([llm.py](app/analysis/llm.py)). 429는 대기를 더 길게 둔다.

## 10. 테스트와 평가

- 단위·통합 테스트: `docker exec real-estate-backend-1 python -m pytest -q` (`real_api` 마커는 기본 제외).
- 답변 품질 평가셋: `docker exec real-estate-backend-1 python -m tests.evals.run --name <이름> --baseline <기준 이름>`
  - 실제 LLM과 개발 DB(읽기 전용)로 21개 질문의 **구조적 항목**(호출 Tool, 블록, 되묻기, 수치 경고, 소요 시간)만 점검한다.
  - 결과는 `tests/evals/results/`(git 제외)에 저장하고 기준 결과와 항목별로 비교한다.
  - LLM 응답이 매번 달라서 한두 케이스의 통과·실패 변화는 노이즈일 수 있다. Gemini 429를 피하려고 기본은 순차 실행이다.

## 11. 알려진 한계

- 보충 조회 판별(`classify`)이 단순 키워드라서, 예를 들어 "시세"가 들어간 월세 질문에 매매 조회가 붙을 수 있다.
- 현재 가격은 최근 거래 **중위값 기반 추정**이며 특정 세대의 실제 시세가 아니다. 층 보정이 없으면 그렇게 밝힌다.
- 지역 비교는 강동구까지만 지원한다. 서울 전체 추세와 주변 입주 물량은 확인하지 못한다.
- 수치 검증은 경고만 추가하고 답변을 막지 않는다. 경고가 있으면 원본 거래 내역과 대조해야 한다.
