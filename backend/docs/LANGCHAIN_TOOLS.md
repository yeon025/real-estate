# LangChain · Tool Calling 정리

AI 분석 에이전트(`POST /api/analysis`)에서 tool calling과 LangChain을 어떻게 쓰는지 정리한 문서다.
전체 실행 흐름은 [AI_AGENT.md](AI_AGENT.md)를 본다.

## 1. LangChain 사용 범위

LangChain은 **모델 호출과 Tool 정의의 공통 인터페이스**로만 쓴다.
`AgentExecutor`나 LangGraph는 쓰지 않고, 실행 흐름은 [agent.py](../app/analysis/agent.py)의 `async` 반복문이 관리한다.

| 패키지 | 사용한 것 | 용도 | 위치 |
| --- | --- | --- | --- |
| `langchain-core` | `StructuredTool` | Tool 정의 | [tools.py](../app/analysis/tools.py) |
| `langchain-core` | `SystemMessage`, `HumanMessage`, `AIMessage`, `ToolMessage` | 대화 메시지 구성 | [agent.py](../app/analysis/agent.py) |
| `langchain-core` | `get_usage_metadata_callback` | 평가 시 토큰 사용량 집계 | [harness.py](../tests/evals/harness.py) |
| `langchain-openai` | `ChatOpenAI` | OpenAI 모델 호출 | [llm.py](../app/analysis/llm.py) |
| `langchain-anthropic` | `ChatAnthropic` | Anthropic 모델 호출 | [llm.py](../app/analysis/llm.py) |
| `langchain-google-genai` | `ChatGoogleGenerativeAI` | Google 모델 호출 | [llm.py](../app/analysis/llm.py) |

모델 객체의 메서드는 세 가지를 쓴다.

| 메서드 | 용도 |
| --- | --- |
| `bind_tools(tools)` | Tool 이름·설명·인자 스키마를 모델에 전달 |
| `with_structured_output(FinalAnswer)` | 최종 답변을 Pydantic 스키마 형태로 받음 |
| `ainvoke(messages)` | 비동기 호출 |

### 작동 시점

노란 영역이 tool calling 구간이다. 화살표의 `[LC]`는 LangChain 기능을 쓰는 지점이다.

```mermaid
sequenceDiagram
    participant A as AnalysisAgent<br/>(우리 코드)
    participant L as LangChain
    participant M as LLM API
    participant T as Tool 함수<br/>(DB · 외부 API)

    Note over A,L: 준비
    A->>L: [LC] StructuredTool.from_function — Tool 8개 정의
    A->>L: [LC] bind_tools — 모델에 Tool 목록 연결

    rect rgba(255, 200, 0, 0.18)
        Note over A,T: Tool 선택 루프 (tool calling)
        loop LLM이 Tool을 요청하는 동안 (한도 안에서)
            A->>L: [LC] ainvoke(messages)
            L->>M: 질문 + Tool 이름·설명·인자 스키마
            M-->>L: 호출 요청 (Tool 이름, 인자)
            L-->>A: [LC] AIMessage.tool_calls
            A->>A: 인자·중복·한도 검사
            A->>L: [LC] tool.ainvoke(args)
            L->>T: 백엔드 함수 실행
            T-->>L: 결과
            L-->>A: 결과
            A->>A: source_id 부여, [LC] ToolMessage로 대화에 추가
        end
    end

    Note over A,T: 필수 자료 보충 — 빠진 자료가 있을 때만, LLM 요청 없이 코드가 실행
    A->>L: [LC] tool.ainvoke(args)
    L->>T: 백엔드 함수 실행
    T-->>A: 결과

    Note over A,M: 최종 답변
    A->>L: [LC] with_structured_output(FinalAnswer).ainvoke
    L->>M: 수집 자료 요약 + 답변 스키마
    M-->>L: 스키마 형식의 응답
    L-->>A: FinalAnswer 객체
    A->>A: 출처·수치 검증 (미확인 수치가 있으면 최종 답변 1회 재작성)
```

## 2. 모델 설정

| 설정 | 설명 |
| --- | --- |
| `LLM_PROVIDER` | `openai` \| `anthropic` \| `google` |
| `LLM_MODEL` | 주 모델 |
| `LLM_API_KEY` | API 키 |
| `LLM_FALLBACK_MODEL` | 예비 모델. 비어 있으면 사용하지 않음 |

- 공통 옵션: `temperature=0`, `timeout=60`, `max_retries=1` (Anthropic은 `max_tokens=4096` 추가)
- 예비 모델: 주 모델이 429·500·502·503·504로 실패하면 같은 제공자의 예비 모델로 한 번 더 호출한다(`FallbackLLM`).
- 재시도: `_llm_call`이 같은 오류를 최대 3회 재시도한다. 대기 시간은 2초부터 두 배씩 늘고, 429는 최소 8초다. 남은 실행 시간이 부족하면 재시도하지 않는다.

## 3. Tool 목록

`build_tools(ctx)`가 요청마다 `StructuredTool.from_function`으로 8개를 만든다.
DB 세션·단지·사용자는 `ctx`에 묶여 있어 LLM이 지정할 수 없다.

| Tool | 하는 일 | 데이터 출처 | 인자 (`?`는 선택) |
| --- | --- | --- | --- |
| `get_sale_data` | 기간별 매매 실거래 통계와 최근 거래 | 내부 DB | `date_from`, `date_to`, `area?` |
| `get_rent_data` | 기간별 전세·월세 실거래 통계 | 내부 DB | `rent_type`, `date_from`, `date_to`, `area?` |
| `get_price_statistics` | 같은 길이의 직전 기간과 비교, 전세가율 | 내부 DB | `deal_type`, `date_from`, `date_to`, `area?` |
| `analyze_purchase` | 매수가 적정성, 수익률, 위험 지표 | 내부 DB | `purchase_date`, `price`, `area`, `floor?`, `jeonse_deposit?`, `extra_costs?`, `as_of?` |
| `get_official_price` | 공동주택 공시가격의 연도별 변화 | 브이월드 | `dong?`, `ho?` |
| `search_news` | 뉴스 기사 검색 | 네이버 뉴스 | `query`, `date_from?`, `date_to?`, `max_results?` |
| `search_policy` | 정부 정책 자료 검색 | 국토교통부 보도자료, 정책브리핑 | `query`, `date_from?`, `date_to?`, `policy_field?`, `organization?`, `around_date?`, `max_results?` |
| `get_economic_data` | 기준금리·주택담보대출 금리 | 한국은행 ECOS | `indicator`, `date_from`, `date_to` |

- 인자 스키마는 Tool마다 Pydantic 모델(`args_schema`)로 정의한다. 선택지가 정해진 값은 `Literal`, 범위가 있는 값은 `ge`/`le`로 제한한다.
- Tool의 `description`에는 하는 일과 함께 **언제 써야 하는지**를 적는다.
- 지표 코드나 SQL은 LLM이 넘길 수 없다.

## 4. Tool calling 실행 흐름

1. `llm.bind_tools(tools)`로 Tool을 붙인 모델을 만든다.
2. 시스템 프롬프트와 질문을 보낸다.
3. 응답의 `ai.tool_calls`가 비어 있으면 반복을 끝낸다.
4. 있으면 `_execute`가 호출을 하나씩 순서대로 처리한다.
5. 결과를 `ToolMessage(tool_call_id=...)`로 대화에 추가하고 2로 돌아간다.
6. 반복이 끝나면 필요한 자료를 보충 조회하고 최종 답변을 만든다.

LLM은 호출을 **요청**만 하고, 실행 여부는 코드가 정한다.

### 실행 전 검사 (`_execute`)

| 순서 | 검사 | 걸리면 |
| --- | --- | --- |
| 1 | 존재하는 Tool인가 | `invalid_args` |
| 2 | 인자가 `args_schema`를 통과하는가 | `invalid_args` |
| 3 | 같은 인자로 이미 실행했는가 | `skipped_duplicate` |
| 4 | 호출 횟수 한도 안인가 | `skipped_limit` |
| 5 | 외부 API 예산이 남았는가 | `skipped_limit` |

거절하거나 실패한 경우에도 사유를 `ToolMessage`로 돌려줘서 LLM이 인자를 고치거나 답변으로 넘어가게 한다.

### 한도

| 항목 | 값 |
| --- | --- |
| LLM 호출 (`AGENT_MAX_LLM_CALLS`) | 8회. 선택 루프는 마지막 1회를 최종 답변용으로 남김 |
| 첫 라운드 Tool 호출 (`AGENT_MAX_INITIAL_CALLS`) | 6회 |
| 이후 라운드 Tool 호출 (`AGENT_MAX_FOLLOWUP_CALLS`) | 3회 |
| 외부 API 호출 (`AGENT_MAX_EXTERNAL_API_CALLS`) | 40회 |
| Tool 1회 실행 시간 (`AGENT_TOOL_TIMEOUT_SEC`) | 20초 |
| 전체 실행 시간 (`AGENT_TOTAL_TIMEOUT_SEC`) | 120초 |
| 거절된 호출 누적 | 6회가 되면 루프 종료 |
| 남은 시간 | 25초 미만이면 Tool을 더 호출하지 않음 |
| Tool 결과 길이 | 15,000자를 넘으면 잘라서 전달 |

외부 API 예산은 실행 전에 Tool별 상한(`search_news` 2, `search_policy` 18, `get_economic_data` 1, `get_official_price` 2)만큼 미리 차감한다.

## 5. 최종 답변 (Structured Output)

- `with_structured_output(FinalAnswer)`로 받는다. 필드는 `summary`, `detail`, `confirmed_facts`, `possible_causes`, `unverified`, `clarification_question`, `verdict`다.
- Tool 선택 때의 메시지 이력을 그대로 넘기지 않는다. 실행 결과를 평문으로 요약해(`_digest`) 시스템 프롬프트와 함께 새로 보낸다. 제공자마다 다른 tool-call 메시지 규칙을 피하기 위해서다.

## 6. LLM 결과를 코드로 보정

| 항목 | 처리 |
| --- | --- |
| 필수 자료 누락 | 질문 키워드로 판별해 코드가 직접 Tool 실행 ([supplement.py](../app/analysis/supplement.py)) |
| 출처 | 성공한 결과에 코드가 `source_id`를 부여. 없는 ID는 버리고, 근거 없는 주장은 `unverified`로 이동 |
| 수치 | 자료에서 확인되지 않는 금액·비율이 있으면 한 번 다시 작성 (`AGENT_NUMBER_REWRITE`) |
