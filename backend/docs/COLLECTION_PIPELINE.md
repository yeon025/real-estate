# 데이터 수집 파이프라인 정리

관리자 "데이터 수집"/"수집 이력"/"API 관리"/"데이터 현황" 화면이 쓰는, 외부 공공데이터 API를 호출해 DB에 적재하는 과정과
매칭 안 된 데이터를 정리(삭제)하는 과정을 **코어 → 모듈 → 워크** 세 단위로 정리한 문서다. 코드는 [app/collection/](../app/collection/)에 있다.

| 단위 | 의미 |
|---|---|
| 코어 (Core) | 개별 기능 하나를 수행하는 단위 |
| 모듈 (Module) | 여러 코어를 조합한 업무 단위 |
| 워크 (Work) | 모듈을 순서대로 실행해 관리자 작업 하나를 끝내는 단위 |

## 1. 한눈에 보기

```mermaid
flowchart LR
    subgraph W1["워크 1 · 미리보기 (call)"]
        M1["모듈 1<br/>이력 관리"] --> C4{"코어 4<br/>kind 확인"}
        C4 --> M2["모듈 2<br/>외부 조회"] --> M3["모듈 3<br/>정규화·결과 확정"]
        C4 -. "kind=rematch" .-> M4["모듈 4<br/>재매칭 계산"]
    end
    subgraph W2["워크 2 · 저장 (apply)"]
        M5["모듈 5<br/>건물 해석"] --> M6["모듈 6<br/>DB 반영"]
    end
    subgraph W3["워크 3 · 정리 (cleanup)"]
        M7["모듈 7<br/>미매칭 삭제"]
    end
    W1 -- "collection_jobs.parsed_items" --> W2
    W1 ~~~ W3
    style C4 font-size:12px
```

- **call → apply 2단계**다. 워크 1은 외부 API를 호출·파싱만 하고 데이터 테이블(`complexes`/`apartments`/`sale_transactions`/`rent_transactions`)은 건드리지 않는다. 워크 2는 워크 1이 남긴 결과를 읽어 upsert하며, 외부 API를 다시 부르지 않는다.
- 관리자가 미리보기를 보고 저장 여부를 직접 판단하는 수동 흐름이며, **자동 수집 스케줄러는 없다**.
- 지원하는 `kind`는 `sale`(매매), `rent`(전월세), `complex_list`(단지 목록), `complex_info`(단지 상세), `rematch`(단지 재매칭) 5가지다.
- 모든 호출 기록은 `collection_jobs` 테이블(모델: [app/db/models.py](../app/db/models.py)의 `CollectionJob`)에 남는다.

| 파일 | 담당 |
|---|---|
| [app/collection/pipeline.py](../app/collection/pipeline.py) | 워크 1·2 |
| [app/collection/parsing.py](../app/collection/parsing.py) | 원본 응답 파싱/정규화 |
| [app/collection/matching.py](../app/collection/matching.py) | 단지 매칭 규칙 |
| [app/collection/cleanup.py](../app/collection/cleanup.py) | 워크 3 |
| [app/services/](../app/services/) | 외부 API 호출 함수 |
| [app/routers/admin.py](../app/routers/admin.py) | 라우터 (`role=admin` 필요) |

## 2. 코어 (Core)

"(인라인)"은 별도 함수가 아니라 괄호 안 함수의 본문에 들어 있는 로직이다.

| 번호 | 코어 | 함수명 | 역할 |
|---|---|---|---|
| 1 | 미리보기 만료 | `expire_stale_previews` | 3일 지난 `previewed` job을 `failed`로 만료 |
| 2 | 이력 정리 | `trim_job_history` | 상한을 넘은 종결 job을 오래된 것부터 삭제 |
| 3 | 미리보기 재사용 | `_find_reusable_preview` | 같은 조건의 유효한 `previewed` job 검색 |
| 4 | kind 확인 | (인라인: `_call`) | 지원하는 `kind`인지 확인 |
| 5 | 재매칭 파라미터 확인 | (인라인: `_rematch_call`) | `sgg_cd`와 `target`이 맞는지 확인 |
| 6 | 사전 경고 | `_sale_rent_precondition_warning` | 해당 지역 단지 목록이 없으면 경고 생성 |
| 7 | API 조회 | `get_apartment_sales` · `get_apartment_rents` · `get_apartment_complexes` · `get_apartment_info` | 외부 API 요청 한 건 실행 |
| 8 | 재시도 조회 | `_fetch_sale_rent_page` · `_fetch_complex_list_page` · `_fetch_complex_info_retry` | 빈/오류 응답이면 같은 요청 재시도 |
| 9 | 응답 판정 | (인라인: `_call`) | 호출 실패, 빈 본문, 파싱 실패, 공식 API 오류 구분 |
| 10 | XML 파싱 | `parse_molit_xml` | 매매/전월세 XML 봉투를 `ParsedBatch`로 변환 |
| 11 | 항목 정규화 | `normalize_sale_item` · `normalize_rent_item` · `normalize_complex_list_item` · `normalize_complex_info` | 원본 필드를 DB 컬럼에 맞게 변환, 비정상 값 제외 |
| 12 | 단지 매칭 | `match_complex_id` | 거래/건물에 연결할 단지(`kapt_code`) 판정 |
| 13 | 기존 건물 조회 | `_prefetch_apartments` | 이미 있는 건물을 IN 쿼리로 일괄 조회 |
| 14 | 신규 건물 생성 | `_bulk_insert_new_apartments` | 없는 건물을 일괄 INSERT |
| 15 | 정리 안전 확인 | `_check_safety` | 단지 목록이 없는 구의 삭제 차단 |
| 16 | 미매칭 건물 조회 | `_unmatched_apartment_ids` | 그 구의 `complex_id`가 빈 건물 id 목록 |

코어별 입력·출력 데이터는 [COLLECTION_IO.md](COLLECTION_IO.md)에 JSON 형태로 정리했다.

## 3. 모듈 (Module)

| 모듈 | 담당 코어 | 함수 | 역할 |
|---|---|---|---|
| 1 · 이력 관리 | 1, 2, 3 | `call` 앞부분 | 만료·용량 정리 후 재사용할 미리보기 확인 |
| 2 · 외부 조회 | 4, 6, 7, 8, 9 | `_call` | `kind` 확인, 사전 경고, API 호출, 응답 판정, 페이지 이어 받기 |
| 3 · 정규화·결과 확정 | 10, 11 | `_call` | 항목 변환, 제외 사유 취합, job 상태 결정 |
| 4 · 재매칭 계산 | 5, 12 | `_rematch_call` | 재매칭 파라미터 확인, 새로 연결할 수 있는 건물과 거래 건수 계산 |
| 5 · 건물 해석 | 12, 13, 14 | `_resolve_apartments` | 거래가 속한 `apartments.id` 확보 |
| 6 · DB 반영 | - | `apply` | `kind`별 upsert와 job 마감 |
| 7 · 미매칭 삭제 | 15, 16 | `cleanup.preview` · `cleanup.confirm` | 삭제 대상 집계와 삭제 |

코어 4(`kind` 확인)는 `_call`에서 모듈 2와 모듈 4로 나뉘기 전에 실행한다.

## 4. 워크 1 · 미리보기 (`call`)

```plaintext
코어 1~3 · 모듈 1 이력 관리      → 재사용할 job이 있으면 여기서 반환
   ↓
코어 4 · kind 확인              → rematch면 모듈 4 재매칭 계산으로 분기
   ↓
코어 6~9 · 모듈 2 외부 조회      (페이지마다 반복)
   ↓
코어 10~11 · 모듈 3 정규화·확정
   ↓
collection_jobs에 저장 (parsed_items)
```

### 4-1. 모듈 1 · 이력 관리

| 코어 | 내용 |
|---|---|
| 1 | `PREVIEW_TTL`(3일)이 지난 `previewed` job을 만료시킨다. 별도 스케줄러 없이 `call()` 시작 시 실행한다. |
| 2 | `collection_jobs` 행 수가 `JOB_HISTORY_MAX_ROWS`(10000)를 넘으면 `success`/`failed`/`warning` job을 오래된 것부터 초과분만큼 지운다. `previewed`/`applying`은 남긴다. |
| 3 | 만료되지 않은 `previewed` job 중 `request_params`가 완전히 같은 것이 있으면 그대로 돌려준다. `rematch`는 DB의 최신 매칭 상태를 봐야 하므로 재사용하지 않는다. |

### 4-2. 모듈 2 · 외부 조회

| `kind` | 코어 7 (서비스 함수) | 식별 파라미터 | API |
|---|---|---|---|
| `sale` | `apartment_sale_service.get_apartment_sales` | `lawd_cd`, `deal_ymd` | RTMSDataSvcAptTrade, XML |
| `rent` | `apartment_rent_service.get_apartment_rents` | `lawd_cd`, `deal_ymd` | RTMSDataSvcAptRent, XML |
| `complex_list` | `complex_service.get_apartment_complexes` | `sigungu_code` | AptListService4, JSON |
| `complex_info` | `apartment_info_service.get_apartment_info` | `kapt_code` | AptBasisInfoServiceV5(`getAphusBassInfoV5`), JSON |

- **사전 경고**: `sale`/`rent`는 해당 `lawd_cd`의 `complexes`가 비어 있으면 수집은 계속하되 "단지 목록 필요" 경고를 job에 남긴다.
- **페이지네이션**: `totalCount`를 다 받을 때까지 다음 페이지를 호출하되 `MAX_PAGES`(50)를 넘지 않는다. 중간 페이지를 끝내 못 받으면 "일부 페이지 수집 실패"로 표시하고, 그때까지 받은 것만 남긴다.
- **재시도**: 최대 `PAGE_RETRY_ATTEMPTS`(3회), 간격 `PAGE_RETRY_DELAY_SEC`(0.5초). 1페이지가 비어 와도 바로 "데이터 없음"으로 단정하지 않고 다시 확인한다(레이트리밋 추정 현상이 관찰됨).
- `complex_info`는 `item`이 없으면 재시도한다. 존재하는 kaptCode에도 오류 봉투가 섞여 오는 경우가 있다.

### 4-3. 모듈 3 · 정규화·결과 확정

- 필수 필드 누락, 숫자 변환 실패, 전용면적(0 초과 1000 미만) 또는 층(-10~200)이 비정상인 항목은 제외한다. 이런 값이 들어가면 INSERT 전체가 실패한다.
- XML API는 모두 문자열로, `AptBasisInfoServiceV5`는 JSON 숫자로 주므로 `_parse_int`/`_parse_float`는 둘 다 받는다.
- 제외 사유는 `error_detail`에 최대 10건까지 남긴다.
- 반영 가능한 항목이 하나라도 있으면 `previewed`, 없으면 `failed`다.
- 정규화 결과는 `collection_jobs.parsed_items`(JSON)에만 담는다.

### 4-4. 모듈 4 · 재매칭 계산 (`kind=rematch`)

외부 API를 부르지 않는 경로로, 모듈 2·3 대신 실행한다. 파라미터는 `sgg_cd`, `target`(`sale`\|`rent`)이다.

아직 단지에 연결되지 않은 건물(`apartments.complex_id IS NULL`)을 `(아파트명, 법정동, 지번, 준공연도)` 조합으로 묶어 조합당 한 번만 코어 12을 실행한다. 미리보기 건수는 조합 수가 아니라 새로 연결될 거래 행 수다.

## 5. 워크 2 · 저장 (`apply`)

```plaintext
previewed 상태·만료 여부 확인
   ↓
parsed_items 읽기 (외부 API 재호출 없음)
   ↓
코어 12~14 · 모듈 5 건물 해석    (sale/rent만)
   ↓
모듈 6 · DB 반영
   ↓
job 마감
```

### 5-1. 모듈 5 · 건물 해석

거래 테이블은 건물 정보를 직접 갖지 않고 `apartments`를 참조한다(거래는 수십만 행, 건물은 수백 개).

1. **코어 13**: job에 등장하는 건물 키(`apt_seq`가 있으면 그 값, 없으면 `(시군구, 법정동, 지번, 건물명)`)로 기존 건물을 일괄 조회한다.
2. **코어 12**: 건물마다 연결할 단지를 판정한다. 기존 건물은 새로 연결할 수 있게 된 경우에 `complex_id`를 갱신하며, 연결을 끊지는 않는다.
3. **코어 14**: 없는 건물은 `ON CONFLICT DO NOTHING`으로 한 번에 생성한다.

### 5-2. 모듈 6 · DB 반영

| `kind` | 대상 | 중복 판별 | 방식 |
|---|---|---|---|
| `sale` | `sale_transactions` | PK(`apartment_id`+`floor`+거래일+금액) | 500건 단위 `ON CONFLICT DO NOTHING` |
| `rent` | `rent_transactions` | PK(`apartment_id`+`floor`+거래일+보증금+월세) | 500건 단위 `ON CONFLICT DO NOTHING` |
| `complex_list` | `complexes` | PK(`kapt_code`) | 500건 단위 `ON CONFLICT DO UPDATE`. 같은 `kapt_code`는 나중 값으로 먼저 합친다 |
| `complex_info` | `complexes` | PK(`kapt_code`) | 건별 조회 후 추가/갱신 |
| `rematch` | `apartments.complex_id` | - | `complex_id IS NULL`인 건물만 갱신 |

- 3일이 지난 job은 반영 시점에 한 번 더 확인해 거부한다.
- 반영이 끝나면 `parsed_items`를 비운다. `raw_response`는 `success`면 버리고 `warning`이면 앞 5000자만 남긴다.

## 6. 단지 매칭 규칙 (코어 12)

같은 시군구(`sgg_cd`) 안에서 다음 순서로 판정한다.

1. **주소 매칭(우선)**: 거래의 `(법정동, 지번)`과 `Complex.address`에서 뽑은 `(법정동, 지번)`이 정확히 하나만 일치하면 연결한다. 단, 거래의 준공연도와 단지의 준공일이 10년 넘게 차이 나면 버리고 2번으로 넘어간다(재건축 단지가 옛 건물의 지번을 물려받은 사례 대응).
2. **이름 매칭(대안)**: 공백과 "아파트"/"단지" 접미사를 지운 이름이 정확히 하나만 일치하면 연결한다.
3. 둘 다 0개 또는 2개 이상이면 `complex_id = None`으로 남긴다.

시군구별 단지 목록은 `rows_cache`에 캐싱해 같은 쿼리의 반복을 막는다.

## 7. 워크 3 · 정리 (`cleanup`)

매칭에 실패한 거래도 일단 저장한다. 관리자가 어느 구의 매칭이 **충분히 끝났다고 직접 판단**하면 그 구의 미매칭 거래/건물을 삭제할 수 있다.

```plaintext
코어 15 안전 확인 → 코어 16 대상 조회 → preview (건수만 집계)
                                          ↓ 관리자 확정
코어 15 안전 확인 → 코어 16 대상 조회 → confirm (거래 삭제 → 건물 삭제 → 이력 기록)
```

- **대상**: 그 구(`sgg_cd`)에서 `complex_id IS NULL`인 건물과 그 건물의 매매/전월세 거래 전부. 단지에 연결된 건물/거래는 건드리지 않는다.
- **안전장치**: 그 구의 단지 목록이 하나도 없으면 `400 CLEANUP_BLOCKED`로 막는다. 매칭에 실패한 것이 아니라 시도조차 못 한 상태이기 때문이다.
- **삭제 순서**: 외래키 때문에 거래를 먼저 지우고 건물을 지운다.
- **되돌릴 수 없음**: 복구하려면 해당 지역·월을 외부 API로 다시 수집해야 한다.
- **이력 기록**: `kind="cleanup"`으로 건수만 남긴다. `added_count`는 지워진 거래 수(매매+전월세), `updated_count`는 지워진 건물 수다.

## 8. 관련 API 엔드포인트

| 경로 | 워크 | 설명 |
|---|---|---|
| `POST /api/admin/collect/{kind}/call` | 1 | 외부 API 호출 + 미리보기. `{ "params": {...} }` 본문, 응답에 `jobId`/`state`/`previewCount`/`samplePreview`(최대 5건) 포함 |
| `POST /api/admin/collect/apply` | 2 | `{ "jobId": n }` 본문으로 해당 job 반영 |
| `POST /api/admin/cleanup/{sgg_cd}/preview` | 3 | 삭제 대상 건수만 집계 |
| `POST /api/admin/cleanup/{sgg_cd}/confirm` | 3 | 같은 조건으로 실제 삭제 |
| `GET /api/admin/jobs` | - | 수집 이력 목록 (`kind`/`state`/`sgg` 필터, `page`+`size`) |
| `GET /api/admin/jobs/{job_id}` | - | 수집 이력 상세 (원본 응답 포함) |
| `GET /api/admin/external-apis` | - | `kind`별 호출 횟수/성공률/평균 응답시간 집계 |
| `POST /api/admin/external-apis/{kind}/test` | - | 서비스 함수 1회 호출로 연결 확인 |

## 9. 없는 것 (의도적으로 안 만든 것)

- **자동 수집 스케줄러**: 작동하지 않는 스케줄러를 작동하는 것처럼 보이게 하지 않으려고 제외했다. 재수집은 관리자가 같은 조건으로 `call`을 다시 호출한다.
- **별도 API 호출 이력 테이블**: 호출 통계는 `collection_jobs`를 `GROUP BY kind`로 집계한다.
- **`official_price`(공시가격) kind**: `KINDS`에서 빠졌다(`400 INVALID_KIND`). 공시가격은 사용자 화면이 브이월드를 직접 호출해 제공한다.
- **미매칭 데이터의 자동 삭제**: 워크 3도 관리자가 구 단위로 확정해야만 실행된다.
