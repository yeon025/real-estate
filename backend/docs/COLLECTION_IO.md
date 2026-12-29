# 데이터 수집 코어별 입출력

[COLLECTION_PIPELINE.md](COLLECTION_PIPELINE.md)의 코어 1~16가 주고받는 데이터를 JSON 형태로 정리한 문서다.

- 아래 값은 형태를 보여주기 위한 가상의 값이다.
- DB를 쓰는 코어가 공통으로 받는 DB 세션(`db`)은 생략했다.
- 코드의 튜플은 JSON 배열로, 튜플을 키로 쓰는 dict는 `{ "key": [...], ... }` 배열로 적었다.
- 금액 단위는 만원이다.
- **Input**: 코어(함수)에 넣는 값
- **Output**: 코어가 실행 후 돌려주는 값

## 코어 1 · 미리보기 만료

3일 안에 저장하지 않은 미리보기를 만료시킨다.

### Input

넣는 값이 없다.

```json
{}
```

### Output

만료 처리한 미리보기 job의 건수.

```json
2
```

## 코어 2 · 이력 정리

수집 이력이 10000건을 넘으면 끝난 작업 중 오래된 것부터 지운다.

### Input

넣는 값이 없다.

```json
{}
```

### Output

삭제한 job 이력의 건수.

```json
15
```

## 코어 3 · 미리보기 재사용

같은 조건의 미리보기가 있으면 다시 써서 외부 API 재호출을 막는다. (`rematch` 제외)

### Input

`kind`: 수집 종류. `params`: 수집 조건.

```json
{
  "kind": "sale",
  "params": {
    "lawd_cd": "11740",
    "deal_ymd": "202611"
  }
}
```

`params`는 `kind`마다 다르다.

| `kind` | `params` |
|---|---|
| `sale`, `rent` | `{ "lawd_cd": "11740", "deal_ymd": "202611" }` |
| `complex_list` | `{ "sigungu_code": "11740" }` |
| `complex_info` | `{ "kapt_code": "A00000001" }` |
| `rematch` | `{ "sgg_cd": "11740", "target": "sale" }` |

`sale`/`rent`/`complex_list`의 `params`에는 `page_no`, `num_of_rows`(기본 100)를 더할 수 있다.

### Output

같은 조건의 `previewed` job. 없으면 `null`.

```json
{
  "id": 101,
  "kind": "sale",
  "method": "수동",
  "state": "previewed",
  "request_params": {
    "lawd_cd": "11740",
    "deal_ymd": "202611"
  },
  "http_status": 200,
  "requested_count": 120,
  "added_count": null,
  "updated_count": null,
  "failed_count": 0,
  "parsed_items": [],
  "raw_response": "<response>...</response>",
  "error_title": null,
  "error_detail": null,
  "requested_at": "2026-12-01T09:00:00Z",
  "responded_at": "2026-12-01T09:00:01Z",
  "duration_ms": 850
}
```

`parsed_items`의 항목 형태는 코어 11의 Output과 같다.

## 코어 4 · kind 확인

지원하는 수집 종류인지 확인한다. 모든 수집 요청에서 실행한다(`_call`).

### Input

`kind`: 수집 종류. 이 값이 `sale`, `rent`, `complex_list`, `complex_info`, `rematch` 중 하나인지 본다.

```json
{
  "kind": "complex_list"
}
```

### Output

통과하면 반환값 없이 다음 단계로 넘어간다. 실패하면 `PipelineError`가 발생하고, API는 아래 `400` 응답을 돌려준다.

```json
{
  "detail": {
    "code": "INVALID_KIND",
    "message": "알 수 없는 kind: abc"
  }
}
```

## 코어 5 · 재매칭 파라미터 확인

재매칭에 필요한 값이 맞는지 확인한다. `kind=rematch`일 때만 실행한다(`_rematch_call`).

### Input

`params.sgg_cd`: 값이 있는지 본다. `params.target`: 다시 매칭할 거래 종류로, `sale`(매매) 또는 `rent`(전월세)인지 본다.

```json
{
  "sgg_cd": "11740",
  "target": "sale"
}
```

### Output

통과하면 반환값 없이 재매칭 계산으로 넘어간다. 실패하면 `PipelineError`가 발생하고, API는 아래 `400` 응답을 돌려준다.

```json
{
  "detail": {
    "code": "INVALID_KIND",
    "message": "sgg_cd와 target(sale|rent)이 필요합니다."
  }
}
```

`sale`/`rent`/`complex_list`/`complex_info` 요청의 `params`(`lawd_cd`, `deal_ymd`, `sigungu_code`, `kapt_code`)는 코어 4와 5에서 검사하지 않는다.

## 코어 6 · 사전 경고

매매/전월세 수집 지역에 단지 목록이 없으면 경고를 만든다.

### Input

`lawd_cd`: 수집하려는 지역의 시군구 코드.

```json
{
  "lawd_cd": "11740"
}
```

### Output

경고 문구. 해당 지역의 단지 목록이 있으면 `null`.

```json
"등록된 단지가 없습니다. 먼저 단지 목록을 수집하세요."
```

## 코어 7 · API 조회

외부 공공데이터 API를 호출한다.

### Input

서비스 함수별 호출 파라미터.

```json
{
  "get_apartment_sales": {
    "lawd_cd": "11740",
    "deal_ymd": "202611",
    "page_no": 1,
    "num_of_rows": 100
  },
  "get_apartment_rents": {
    "lawd_cd": "11740",
    "deal_ymd": "202611",
    "page_no": 1,
    "num_of_rows": 100
  },
  "get_apartment_complexes": {
    "sigungu_code": "11740",
    "page_no": 1,
    "num_of_rows": 100
  },
  "get_apartment_info": {
    "kapt_code": "A00000001"
  }
}
```

### Output

API 응답(`ServiceResult`). 매매/전월세는 `raw`의 XML을, 단지 API는 `json`을 사용한다.

```json
{
  "ok": true,
  "status_code": 200,
  "json": {},
  "raw": "응답 본문 원문"
}
```

단지 목록의 `json`

```json
{
  "response": {
    "body": {
      "items": [{"kaptCode": "A00000001", "kaptName": "예시아파트", "bjdCode": "1174010900"}],
      "totalCount": 1
    }
  }
}
```

단지 상세의 `json`

```json
{
  "response": {
    "body": {
      "item": {
        "kaptCode": "A00000001",
        "kaptName": "예시아파트",
        "kaptAddr": "서울특별시 강동구 둔촌동 1 예시아파트",
        "doroJuso": "서울특별시 강동구 예시로 1 예시아파트",
        "kaptdaCnt": 500,
        "kaptUsedate": "20100315",
        "codeSaleNm": "분양",
        "bjdCode": "1174010900"
      }
    }
  }
}
```

연결에 실패한 경우

```json
{
  "ok": false,
  "error": "connection_error",
  "detail": "연결 실패 사유"
}
```

## 코어 8 · 재시도 조회

응답이 비었거나 오류이면 다시 호출한다.

### `_fetch_sale_rent_page`

#### Input

호출할 함수와 요청 파라미터.

```json
{
  "service_fn": "get_apartment_sales",
  "lawd_cd": "11740",
  "deal_ymd": "202611",
  "page_no": 2,
  "num_of_rows": 100
}
```

#### Output

`[API 응답, ParsedBatch]`. 재시도까지 실패하면 `[null, null]`.

```json
[
  {
    "ok": true,
    "status_code": 200,
    "raw": "<response>...</response>"
  },
  {
    "result_code": "000",
    "result_msg": "OK",
    "total_count": 120,
    "items": []
  }
]
```

### `_fetch_complex_list_page`

#### Input

요청 파라미터.

```json
{
  "sigungu_code": "11740",
  "page_no": 2,
  "num_of_rows": 100
}
```

#### Output

`[API 응답, 원본 단지 항목 목록]`. 재시도까지 실패하면 `[null, null]`.

```json
[
  {
    "ok": true,
    "status_code": 200,
    "json": {}
  },
  [{"kaptCode": "A00000001", "kaptName": "예시아파트", "bjdCode": "1174010900"}]
]
```

### `_fetch_complex_info_retry`

#### Input

요청 파라미터.

```json
{
  "kapt_code": "A00000001"
}
```

#### Output

API 응답. 재시도까지 실패하면 마지막 응답.

```json
{
  "ok": true,
  "status_code": 200,
  "json": {}
}
```

## 코어 9 · 응답 판정

응답이 처리할 수 있는 상태인지 가려낸다.

### Input

코어 7이 돌려준 API 응답(`ServiceResult`). 아래는 실패 응답의 예다.

```json
{
  "ok": false,
  "status_code": 500,
  "raw": "..."
}
```

### Output

저장하는 `failed` job의 내용. 정상 응답이면 job 대신 원본 항목 목록을 다음 코어로 넘긴다.

```json
{
  "state": "failed",
  "http_status": 500,
  "error_title": "외부 API 호출 실패",
  "error_detail": "HTTP 500"
}
```

## 코어 10 · XML 파싱

매매/전월세 XML 응답을 다루기 쉬운 형태로 바꾼다.

### Input

API 응답의 XML 원문 문자열.

```json
"<response><header>...</header><body>...</body></response>"
```

### Output

`ParsedBatch`: 결과 코드, 결과 메시지, 전체 건수, 원본 항목 목록.

```json
{
  "result_code": "000",
  "result_msg": "OK",
  "total_count": 1,
  "items": [
    {
      "aptNm": "예시아파트",
      "sggCd": "11740",
      "umdNm": "둔촌동",
      "jibun": "1",
      "buildYear": "2010",
      "excluUseAr": "84.99",
      "floor": "10",
      "dealYear": "2026",
      "dealMonth": "11",
      "dealDay": "5",
      "dealAmount": "82,500",
      "dealingGbn": "중개거래",
      "cdealType": "",
      "cdealDay": ""
    }
  ]
}
```

## 코어 11 · 항목 정규화

원본 항목을 DB 컬럼에 맞게 바꾸고 잘못된 값은 제외한다.

Input은 API의 원본 항목 1건이고, Output은 `[정규화 결과, 제외 사유]`다.

### 매매

#### Input

원본 항목.

```json
{
  "aptNm": "예시아파트",
  "sggCd": "11740",
  "umdNm": "둔촌동",
  "jibun": "1",
  "buildYear": "2010",
  "excluUseAr": "84.99",
  "floor": "10",
  "dealYear": "2026",
  "dealMonth": "11",
  "dealDay": "5",
  "dealAmount": "82,500",
  "dealingGbn": "중개거래",
  "cdealType": "",
  "cdealDay": ""
}
```

#### Output

DB 컬럼에 맞춘 값. 제외 사유는 `null`.

```json
[
  {
    "apt_nm": "예시아파트",
    "sgg_cd": "11740",
    "umd_nm": "둔촌동",
    "jibun": "1",
    "build_year": 2010,
    "exclu_use_ar": 84.99,
    "floor": 10,
    "deal_year": 2026,
    "deal_month": 11,
    "deal_day": 5,
    "deal_amount": 82500,
    "dealing_gbn": "중개거래",
    "cdeal_type": null,
    "cdeal_day": null
  },
  null
]
```

### 전월세

#### Input

원본 항목.

```json
{
  "aptSeq": "11740-1",
  "aptNm": "예시아파트",
  "sggCd": "11740",
  "umdNm": "둔촌동",
  "jibun": "1",
  "buildYear": "2010",
  "excluUseAr": "84.99",
  "floor": "10",
  "dealYear": "2026",
  "dealMonth": "11",
  "dealDay": "5",
  "deposit": "45,000",
  "monthlyRent": "0",
  "contractType": "신규",
  "contractTerm": "26.12~28.12"
}
```

#### Output

DB 컬럼에 맞춘 값. 제외 사유는 `null`.

```json
[
  {
    "apt_seq": "11740-1",
    "apt_nm": "예시아파트",
    "sgg_cd": "11740",
    "umd_nm": "둔촌동",
    "jibun": "1",
    "build_year": 2010,
    "exclu_use_ar": 84.99,
    "floor": 10,
    "deal_year": 2026,
    "deal_month": 11,
    "deal_day": 5,
    "deposit": 45000,
    "monthly_rent": 0,
    "contract_type": "신규",
    "contract_term": "26.12~28.12"
  },
  null
]
```

### 단지 목록

#### Input

원본 항목.

```json
{
  "kaptCode": "A00000001",
  "kaptName": "예시아파트",
  "bjdCode": "1174010900"
}
```

#### Output

DB 컬럼에 맞춘 값. 제외 사유는 `null`.

```json
[
  {
    "kapt_code": "A00000001",
    "name": "예시아파트",
    "bjd_code": "1174010900",
    "sigungu_code": "11740"
  },
  null
]
```

### 단지 상세

#### Input

원본 항목.

```json
{
  "kaptCode": "A00000001",
  "kaptName": "예시아파트",
  "kaptAddr": "서울특별시 강동구 둔촌동 1 예시아파트",
  "doroJuso": "서울특별시 강동구 예시로 1 예시아파트",
  "kaptdaCnt": 500,
  "kaptUsedate": "20100315",
  "codeSaleNm": "분양",
  "bjdCode": "1174010900"
}
```

#### Output

DB 컬럼에 맞춘 값. 제외 사유는 `null`.

```json
[
  {
    "kapt_code": "A00000001",
    "name": "예시아파트",
    "address": "서울특별시 강동구 둔촌동 1",
    "road_address": "서울특별시 강동구 예시로 1",
    "households": 500,
    "built_date": "2010-03-15",
    "sale_type": "분양",
    "bjd_code": "1174010900",
    "sigungu_code": "11740"
  },
  null
]
```

### 제외되는 경우

#### Input

원본 항목.

```json
{
  "aptNm": "예시아파트",
  "sggCd": "11740",
  "umdNm": "둔촌동",
  "jibun": "1",
  "buildYear": "2010",
  "excluUseAr": "84.99",
  "floor": "",
  "dealYear": "2026",
  "dealMonth": "11",
  "dealDay": "5",
  "dealAmount": "82,500",
  "dealingGbn": "중개거래",
  "cdealType": "",
  "cdealDay": ""
}
```

#### Output

정규화 결과 없이 제외 사유만 담긴다.

```json
[null, "예시아파트(11740): 비정상적인 층 값 - floor=''"]
```

## 코어 12 · 단지 매칭

거래/건물이 어느 단지에 속하는지 찾는다.

### Input

거래/건물의 시군구 코드, 아파트명, 법정동, 지번, 준공연도와 단지 목록 캐시(`rows_cache`).

```json
{
  "sgg_cd": "11740",
  "apt_nm": "예시아파트",
  "umd_nm": "둔촌동",
  "jibun": "1",
  "build_year": 2010,
  "rows_cache": {
    "11740": [["A00000001", "예시아파트", "서울특별시 강동구 둔촌동 1", "2010-03-15"]]
  }
}
```

### Output

연결할 단지의 `kapt_code`. 매칭하지 못하면 `null`.

```json
"A00000001"
```

## 코어 13 · 기존 건물 조회

이미 저장된 건물을 한 번에 조회한다.

### Input

정규화된 거래 항목 목록(여기서는 쓰는 필드만 표시).

```json
[
  {
    "apt_seq": "11740-1",
    "sgg_cd": "11740",
    "umd_nm": "둔촌동",
    "jibun": "1",
    "apt_nm": "예시아파트"
  }
]
```

### Output

이미 DB에 있는 건물 목록. `key`는 건물 키, `apartment`는 건물 정보.

```json
[
  {
    "key": ["11740-1"],
    "apartment": {
      "id": 1,
      "apt_seq": "11740-1",
      "sgg_cd": "11740",
      "umd_nm": "둔촌동",
      "jibun": "1",
      "apt_nm": "예시아파트",
      "build_year": 2010,
      "complex_id": "A00000001"
    }
  }
]
```

## 코어 14 · 신규 건물 생성

저장돼 있지 않은 건물을 한 번에 등록한다.

### Input

새로 만들 건물 목록. `key`는 건물 키, `item`은 건물 정보, `complex_id`는 연결할 단지.

```json
[
  {
    "key": ["", "11740", "둔촌동", "2", "샘플아파트"],
    "item": {
      "sgg_cd": "11740",
      "umd_nm": "둔촌동",
      "jibun": "2",
      "apt_nm": "샘플아파트",
      "build_year": 2015
    },
    "complex_id": null
  }
]
```

### Output

생성한 건물의 `key`와 `apartments.id`.

```json
[{"key": ["", "11740", "둔촌동", "2", "샘플아파트"], "id": 2}]
```

## 코어 15 · 정리 안전 확인

단지 목록이 없는 구의 데이터 삭제를 막는다.

### Input

`sgg_cd`: 정리하려는 구의 시군구 코드.

```json
{
  "sgg_cd": "11740"
}
```

### Output

반환값이 없다(`null`). 단지 목록이 없으면 `CleanupError`가 발생한다.

## 코어 16 · 미매칭 건물 조회

단지에 연결되지 않은 건물을 찾는다.

### Input

`sgg_cd`: 정리하려는 구의 시군구 코드.

```json
{
  "sgg_cd": "11740"
}
```

### Output

단지에 연결되지 않은 건물의 `apartments.id` 목록.

```json
[2, 7, 9]
```
