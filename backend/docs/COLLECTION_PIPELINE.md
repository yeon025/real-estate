# 데이터 수집 파이프라인 정리

관리자 "데이터 수집"/"수집 이력"/"API 관리"/"데이터 현황" 화면이 쓰는, 외부 공공데이터 API를 호출해 DB에 적재하는 과정과
매칭 안 된 데이터를 정리(삭제)하는 과정을 정리한 문서다. 코드는 [app/collection/](../app/collection/)에 있다.

## 1. 한눈에 보기

- **call → apply 2단계**로 나뉜다. `call()`은 외부 API를 호출·파싱만 하고 데이터 테이블(`complexes`/`apartments`/`sale_transactions`/`rent_transactions`)은 건드리지 않는다. `apply()`는 `call()`이 남긴 결과를 다시 읽어 실제로 upsert한다 - 외부 API 재호출 없음.
- 관리자가 미리보기(`call`)를 보고 저장(`apply`) 여부를 직접 판단하는 수동 흐름이며, **자동 수집 스케줄러는 없다**.
- 지원하는 `kind`는 `sale`(매매), `rent`(전월세), `complex_list`(단지 목록), `complex_info`(단지 상세), `rematch`(단지 재매칭) 5가지. `official_price`(공시가격)는 한때 이 파이프라인의 kind였으나 지금은 빠졌고, 사용자 화면이 브이월드를 그때그때 직접 호출하는 방식으로만 제공된다.
- 모든 호출 기록은 `collection_jobs` 테이블(모델: [app/db/models.py](../app/db/models.py)의 `CollectionJob`)에 남는다.
- 매칭 안 된(=단지에 연결 안 된) 거래는 수집을 막지 않고 일단 그대로 저장한다. 그중 구 단위로 더 이상 쌓아둘 필요가 없다고 **관리자가 직접 판단한 것만**, 별도의 미리보기→확정 과정으로 삭제할 수 있다(9장 "정리(cleanup)" 참고) - 이것도 수집과 마찬가지로 자동화하지 않는다.

| 항목 | 값 |
|---|---|
| 핵심 코드 | [app/collection/pipeline.py](../app/collection/pipeline.py) |
| 단지 매칭 규칙 | [app/collection/matching.py](../app/collection/matching.py) |
| 원본 응답 파싱/정규화 | [app/collection/parsing.py](../app/collection/parsing.py) |
| 매칭 안 된 데이터 정리 | [app/collection/cleanup.py](../app/collection/cleanup.py) |
| 외부 API 호출 함수 | [app/services/](../app/services/)의 `apartment_sale_service`, `apartment_rent_service`, `complex_service`, `apartment_info_service` |
| 라우터 | [app/routers/admin.py](../app/routers/admin.py) (`role=admin` 필요) |

## 2. call() - 조회·파싱만, 저장 없음

| 단계 | 내용 |
|---|---|
| 만료 정리 | 매 `call()` 시작 시 `expire_stale_previews()`가 `PREVIEW_TTL`(3일)이 지난 `previewed` job을 `failed`로 만료 처리한다. Supabase 무료 플랜 용량 관리를 위해 별도 스케줄러 없이 `call()`에 얹었다. |
| 같은 조건 재사용 | `rematch`를 제외한 kind에서, 만료되지 않은 `previewed` job 중 `request_params`가 완전히 같은 것이 있으면 외부 API를 다시 부르지 않고 그 job을 그대로 돌려준다(재호출 횟수 절감). `rematch`는 외부 API를 부르지 않고 매번 DB의 최신 매칭 상태를 봐야 하므로 재사용하지 않는다. |
| 이력 행 수 정리 | `trim_job_history()`가 `collection_jobs` 전체 행 수가 `JOB_HISTORY_MAX_ROWS`(10000)를 넘으면, 종결 상태(`success`/`failed`/`warning`)인 job 중 오래된 것부터 초과분만큼 지운다. `previewed`/`applying`은 건드리지 않는다. |
| 사전 경고 | `sale`/`rent`는 해당 `lawd_cd`(시군구코드)의 `complexes`가 비어 있으면 수집 자체는 막지 않되 "단지 목록 필요" 경고를 job에 남긴다. |
| 외부 API 호출 | `kind`별로 대응하는 `services/*` 함수 호출. `complex_info`는 item이 없으면 최대 `PAGE_RETRY_ATTEMPTS`(3회)까지 재시도한다(존재하는 kaptCode에도 레이트리밋 등으로 오류 봉투가 섞여 오는 경우가 있어서). |
| 페이지네이션 | 1페이지에 `num_of_rows`보다 많은 데이터가 있으면 `totalCount`를 다 받을 때까지 다음 페이지를 이어서 호출한다. 안전장치로 `MAX_PAGES`(50)를 넘지 않는다. 중간에 한 페이지라도 끝내 못 받으면 "일부 페이지 수집 실패"로 표시하고, 그때까지 받은 것만 반영 대상으로 남긴다. |
| 빈 응답 재시도 | 1페이지 자체가 빈 응답으로 오는 경우가 실제로 관찰돼(레이트리밋 추정), 바로 "데이터 없음"으로 단정하지 않고 같은 페이지를 재시도한 뒤에도 비면 그때 빈 것으로 처리한다. |
| 정규화 | `parsing.py`의 `normalize_*` 함수로 원본 필드를 DB 컬럼 이름/타입에 맞게 변환한다. 실패한 항목은 저장하지 않고 사유를 모아 `error_detail`에 최대 10건까지 보여준다. |
| job 상태 확정 | 반영 가능한 항목이 하나라도 있으면 `previewed`, 없으면 `failed`. |

`call()`은 데이터 테이블에 아무것도 쓰지 않고, 정규화된 결과를 `collection_jobs.parsed_items`(JSON)에만 담아둔다.

### 2-1. kind별 차이

| kind | 호출하는 서비스 | 식별 파라미터 | 비고 |
|---|---|---|---|
| `sale` | `apartment_sale_service.get_apartment_sales` | `lawd_cd`, `deal_ymd` | RTMSDataSvcAptTrade, XML |
| `rent` | `apartment_rent_service.get_apartment_rents` | `lawd_cd`, `deal_ymd` | RTMSDataSvcAptRent, XML |
| `complex_list` | `complex_service.get_apartment_complexes` | `sigungu_code` | AptListService4, JSON |
| `complex_info` | `apartment_info_service.get_apartment_info` | `kapt_code` | AptBasisInfoServiceV5(`getAphusBassInfoV5`), JSON |
| `rematch` | 없음(외부 API 미호출) | `sgg_cd`, `target`(`sale`\|`rent`) | 이미 저장된 거래 중 `complex_id`가 비어 있는 것만 다시 매칭 |

`rematch`는 외부 API를 부르지 않고, 같은 시군구에서 아직 단지에 연결되지 않은 건물(`apartments.complex_id IS NULL`)을 `(아파트명, 법정동, 지번, 준공연도)` 조합으로 묶어 `match_complex_id()`를 조합 수만큼만 돌린다(행 수만큼이 아니라). 미리보기 건수는 조합 수가 아니라 실제로 새로 연결될 거래 행 수(`row_count` 합)로 보여준다.

## 3. apply() - 실제 upsert

- `previewed` 상태의 job만 반영할 수 있다. `PREVIEW_TTL`이 지난 job은 반영 시점에 다시 한 번 만료 확인 후 거부한다.
- 외부 API를 다시 부르지 않고 `job.parsed_items`만 읽는다.
- 중복 판별은 전부 자연키 `UNIQUE` 제약(서버 생성 surrogate id 없음)으로 하며, 이미 있는 행은 `ON CONFLICT DO NOTHING`(거래) 또는 `DO UPDATE`(단지)로 처리한다.
- 반영이 끝나면 `job.parsed_items`는 비우고(이미 데이터 테이블에 들어갔으므로), `raw_response`는 성공 시 버리고 일부 제외(`warning`)일 때만 앞부분만 남긴다.

| kind | 대상 테이블 | 중복 판별 | 비고 |
|---|---|---|---|
| `sale` | `sale_transactions` | PK(`apartment_id`+`floor`+거래일+금액) | 거래가 속한 건물(`apartments`)을 먼저 배치로 찾거나 새로 만든 뒤, 거래 자체는 500건 단위 청크로 배치 INSERT |
| `rent` | `rent_transactions` | PK(`apartment_id`+`floor`+거래일+보증금+월세) | `sale`과 동일한 건물 해석(`_resolve_apartments`)을 공유 |
| `complex_list` | `complexes` | PK(`kapt_code`) | 500건 단위 청크로 배치 `INSERT ... ON CONFLICT DO UPDATE`. 한 배치 안에 같은 `kapt_code`가 중복되면 먼저 "나중 값이 이김"으로 접은 뒤 INSERT(안 그러면 같은 행을 두 번 건드려 에러) |
| `complex_info` | `complexes` | PK(`kapt_code`) | 보통 한 번에 1건이라 건별 `db.get()` 조회를 그대로 쓴다(배치화 안 함 - 아래 6장 참고) |
| `rematch` | `apartments.complex_id` | - | `call()`과 동일한 조건(`complex_id IS NULL`)을 `UPDATE ... WHERE`에도 다시 걸어, 그 사이 다른 작업이 먼저 채운 건물은 덮어쓰지 않는다 |

### 3-1. 건물(apartments) 해석 - `_resolve_apartments()`

매매/전월세 거래는 건물 정보(이름/법정동/지번/준공연도/단지 연결)를 직접 갖지 않고 `apartments` 테이블을 참조한다(거래는 수십만 행, 건물은 수백 개라 행당 중복 저장을 피하기 위함). `apply()`가 거래를 넣기 전에:

1. 이 job에 등장하는 건물 키(전월세는 `apt_seq` 있으면 그 값, 없으면 `(시군구, 법정동, 지번, 건물명)`)를 모아 **한 번의 IN 쿼리**로 기존 건물을 조회한다(`_prefetch_apartments`).
2. 못 찾은 건물은 `match_complex_id()`로 단지 연결을 시도한 뒤, 신규 건물도 **배치 INSERT**(`ON CONFLICT DO NOTHING`, 500건 단위는 아니고 한 번에)로 만든다(`_bulk_insert_new_apartments`).
3. 이미 있는 건물은, 새로 연결 가능해진 경우에만 `complex_id`를 갱신한다 - 이미 연결된 건물을 이름 표기 차이 등으로 임의로 끊지 않는다.

건물 하나당 조회/생성을 따로 하면 왕복이 건물 수만큼 쌓여 느려진다는 것이 실제로 확인됐다(10장 참고) - 그래서 존재 확인과 신규 생성을 각각 배치 쿼리 한 번으로 묶는다.

## 4. 단지 매칭 규칙 (`match_complex_id`)

매매/전월세 거래를 `complexes`(K-apt 단지)에 연결하는 규칙. 같은 시군구(`sgg_cd`) 안에서:

1. **주소 매칭(우선)**: 거래의 `(법정동, 지번)`과 `Complex.address`에서 뽑아낸 `(법정동, 지번)`이 정확히 하나만 일치하면 그 단지로 연결한다. 단, 거래의 준공연도(`build_year`)가 주어져 있고 그 단지의 공식 준공일(`built_date`)과 10년 넘게 차이 나면 이 매칭을 버리고 2번으로 넘어간다(재건축 단지가 철거 전 옛 건물의 지번을 그대로 물려받아 등록되는 사례 대응).
2. **이름 매칭(대안)**: 공백과 "아파트"/"단지" 접미사를 지운 이름이 정확히 하나만 일치하면 그 단지로 연결한다.
3. 둘 다 0개 또는 2개 이상 걸리면 `complex_id = None`으로 남긴다 - 불확실하면 임의로 연결하지 않는다.

시군구별 단지 목록 조회 결과는 호출자가 넘기는 `rows_cache`에 캐싱된다 - 한 번의 `apply()` 안에서는 거의 항상 같은 시군구라, 건물마다 매번 다시 조회하면 동일한 쿼리를 수백 번 반복하게 되기 때문이다.

## 5. 원본 파싱/정규화 (`parsing.py`)

- `parse_molit_xml()`: 매매/전월세 공통 XML 봉투(`header`/`body`)를 파싱한다.
- `normalize_sale_item` / `normalize_rent_item` / `normalize_complex_list_item` / `normalize_complex_info`: 원본 필드를 DB 컬럼에 맞는 dict로 바꾼다. 필수 필드 누락, 숫자 변환 실패, 전용면적(`exclu_use_ar`, 0 초과 1000 미만) 비정상, 층(`floor`, -10~200) 비정상인 항목은 저장하지 않고 사유를 돌려준다 - 이런 값이 그대로 들어가면 INSERT 전체가 실패하기 때문에 여기서 미리 거른다.
- `_parse_int`/`_parse_float`는 문자열(XML)과 숫자(JSON) 둘 다 받는다 - `AptBasisInfoServiceV5`는 JSON이라 숫자를 그대로 주고, XML 기반 매매/전월세 API는 전부 문자열로 주기 때문.

## 6. 안정성/용량 관리 장치

| 장치 | 내용 |
|---|---|
| 미리보기 만료 (`PREVIEW_TTL` = 3일) | `previewed`인 채로 3일 안에 `apply()`하지 않으면 자동으로 `failed`로 만료되고 `parsed_items`가 비워진다. Supabase 무료 플랜(500MB) 용량 관리 목적. |
| 이력 행 수 상한 (`JOB_HISTORY_MAX_ROWS` = 10000) | `collection_jobs` 전체 행 수가 상한을 넘으면, 종결 상태(`success`/`failed`/`warning`) job 중 오래된 것부터 초과분만큼 지운다. `previewed`/`applying`은 제외. |
| 원본 응답 길이 제한 (`RAW_RESPONSE_KEEP_CHARS` = 5000) | 실패했거나 일부 제외(`warning`)된 job만 원본 응답 앞부분 5000자까지 남기고, 성공한 job은 `raw_response`를 아예 비운다. |
| 페이지 재시도 (`PAGE_RETRY_ATTEMPTS` = 3, `PAGE_RETRY_DELAY_SEC` = 0.5초) | 일시적 레이트리밋 등으로 빈/오류 응답이 왔을 때 같은 페이지를 재시도한다. |
| 페이지 수 상한 (`MAX_PAGES` = 50) | 한 번의 수집 요청이 과도하게 많은 페이지를 반복 호출하지 않도록 막는다. |

## 7. 관련 API 엔드포인트 (`app/routers/admin.py`)

| 경로 | 설명 |
|---|---|
| `POST /api/admin/collect/{kind}/call` | 외부 API 호출 + 미리보기. `{ "params": {...} }` 본문, 응답에 `jobId`/`state`/`previewCount`/`samplePreview`(최대 5건) 포함 |
| `POST /api/admin/collect/apply` | `{ "jobId": n }` 본문으로 해당 job을 실제 반영 |
| `GET /api/admin/jobs` | 수집 이력 목록 (`kind`/`state`/`sgg` 필터, `page`+`size`) |
| `GET /api/admin/jobs/{job_id}` | 수집 이력 상세 (원본 응답 포함) |
| `GET /api/admin/external-apis` | `kind`별 호출 횟수/성공률/평균 응답시간을 `collection_jobs`에서 집계 |
| `POST /api/admin/external-apis/{kind}/test` | 가벼운 파라미터로 서비스 함수 1회 호출해 연결 확인 |
| `POST /api/admin/cleanup/{sgg_cd}/preview` | 그 구에서 단지에 매칭 안 된 건물·거래 건수만 센다(삭제 없음) |
| `POST /api/admin/cleanup/{sgg_cd}/confirm` | `preview`와 같은 조건으로 실제 삭제 (9장 참고) |

## 8. 정리(cleanup) - 구 단위로 매칭 안 된 데이터 삭제

수집(`call`/`apply`)은 단지 매칭에 실패한 거래도 막지 않고 일단 저장한다(4장) - 매칭 실패가 이름 표기 차이 등
일시적인 이유일 수 있어서다. 하지만 시간이 지나도 끝내 안 붙는 데이터가 쌓이면 용량만 차지하므로, 한 구의
매칭이 **충분히 끝났다고 관리자가 직접 판단**하면 그 구의 매칭 안 된 거래/건물을 정리(삭제)할 수 있다.
코드는 [app/collection/cleanup.py](../app/collection/cleanup.py).

- **대상**: 그 구(`sgg_cd`)에서 `apartments.complex_id IS NULL`인 건물과, 그 건물에 딸린 `sale_transactions`/`rent_transactions` 전부. 이미 단지에 연결된 건물/거래는 절대 건드리지 않는다.
- **최소 안전장치**: 그 구의 단지 목록(`complex_list`)을 **한 번도 수집한 적이 없으면 막는다**(`400 CLEANUP_BLOCKED`). 단지 목록이 아예 없는 구는 "매칭에 실패한 것"이 아니라 "매칭을 시도조차 못 한 것"이라, 이 경우까지 지우면 나중에 단지 목록만 채워도 살릴 수 있었던 데이터를 날리게 된다. 이 최소 조건을 빼면 "충분히 끝났는지" 판단은 전적으로 관리자의 몫이다 - `call`/`apply`와 같은 철학으로, 추가 자동 기준을 강제하지 않는다.
- **미리보기→확정 2단계**: `call`/`apply`와 동일한 패턴. `preview()`는 삭제 없이 건수만 세고, `confirm()`이 같은 조건으로 실제 삭제한다.
- **삭제 순서**: 외래키 때문에 거래(`sale_transactions`/`rent_transactions`)를 먼저 지우고, 그 뒤 거래가 하나도 안 남은 건물(`apartments`)을 지운다. 건물만 남으면 다음 수집 때 이미 있는 건물로 다시 잡혀 용량 절감 효과가 없기 때문이다.
- **되돌릴 수 없음**: 삭제된 거래를 복구하려면 해당 지역·월을 외부 API로 다시 호출하는 수밖에 없다.
- **이력 기록**: `collection_jobs`에 `kind="cleanup"`으로 남긴다. `call`/`apply`와 동일하게 용량 관리를 위해 **건수만 기록**하고 개별로 지운 거래/건물 목록은 저장하지 않는다 - `added_count`=지워진 거래 수(매매+전월세 합), `updated_count`=지워진 건물 수로 기존 컬럼을 재해석해서 쓴다(새 컬럼을 추가하지 않음).

## 9. 없는 것 (의도적으로 안 만든 것)

- **자동 수집 스케줄러**: 실제로 작동하지 않는 스케줄러를 작동하는 것처럼 보이게 만들지 않기 위해 통째로 제외했다. 재수집은 관리자가 같은 조건으로 `call`을 다시 호출하면 된다.
- **별도 API 호출 이력 테이블**: 호출 횟수/평균 응답시간/성공률은 전부 `collection_jobs`를 `GROUP BY kind`로 집계해서 구하며, 불필요한 계층을 늘리지 않기 위해 로그 전용 테이블을 따로 두지 않았다.
- **`official_price`(공시가격) kind**: `KINDS`에서 완전히 빠졌다(`/collect/official_price/call` → `400 INVALID_KIND`). 공시가격은 이 call→apply 파이프라인이 아니라 사용자 화면이 브이월드를 그때그때 직접 호출하는 방식으로만 제공된다.
- **매칭 안 된 데이터의 자동 삭제**: 8장의 `cleanup`도 수집과 마찬가지로 자동화하지 않았다 - 시스템이 "충분히 끝났다"를 판단해 알아서 지우게 하지 않고, 관리자가 구 단위로 직접 확정해야만 지워진다.

## 10. 범위에서 제외한 것

[app/services/ecos_service.py](../app/services/ecos_service.py), `molit_press_service.py`, `naver_search_service.py`, `policy_news_service.py`는 이 수집 파이프라인이 아니라 AI 분석 에이전트(`app/analysis/external_tools.py`)가 질문 응답 중에 호출하는 도구다. 분석 결과는 DB에 저장하지 않는다 - 자세한 내용은 [AI_AGENT.md](AI_AGENT.md) 참고.

## 11. 실제로 겪은 성능 문제: `apply()` 지연(11초) → 배치화

Cloud Run 운영 환경에서 `complex_list`/`sale`/`rent` 적용 시 건수에 비례해 몇 초~11초대까지 걸리는 문제가 있었다(로컬 Docker는 왕복 지연이 거의 없어 재현되지 않음). 원인은 DB 자체가 느린 게 아니라(Cloud Run↔DB 왕복 1회 ~66ms로 측정됨), `apply()`가 **건물/단지 하나당 DB 왕복을 하나씩** 내고 있었던 것(`_resolve_apartment()`의 건별 조회, `complex_list` upsert의 건별 `INSERT`). 기존 조회를 IN 조건 배치 조회로, 신규 생성을 청크 단위 배치 INSERT로 바꿔 같은 조건에서 11266ms → 1249ms로 줄였다(커밋 `ab96804`, `83ed8e4`, `d0cd21e`). `complex_info`(단지 상세) 적용은 보통 한 번에 1건만 수집해서 아직 같은 배치화를 하지 않은 채 남아있다.
