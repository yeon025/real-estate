-- collection_jobs 용량 정리 (일회성, Supabase SQL Editor에서 실행)
--
-- 배경: collection_jobs는 2,761행인데 총 80MB (데이터 영역은 3MB) - 나머지는 TOAST로 저장된
-- raw_response(원본 XML/JSON 텍스트)와 parsed_items(JSON)다. 둘 다 적용이 끝난 job에는 중복이다.
--
-- 정책 (코드의 app/collection/pipeline.py 와 동일하게 맞춘다):
--   * success            : parsed_items, raw_response 모두 비움
--   * warning(일부 제외) : parsed_items 비움, raw_response는 앞 5000자만 유지
--   * failed             : parsed_items 비움, raw_response는 앞 5000자만 유지 (디버깅용)
--   * previewed(7일 이내): 아직 저장 대기 중이므로 건드리지 않음
--   * previewed(7일 초과): 만료 처리 -> failed + parsed_items 비움 + raw_response 5000자 유지
--
-- 실행 순서: [A] 현재 상태 확인 -> [B] 정리(트랜잭션) -> [C] 결과 확인 -> [D] VACUUM FULL (단독 실행)
-- [D]는 트랜잭션 안에서 실행할 수 없으므로 반드시 별도 쿼리로 실행한다.


-- ============================================================
-- [A] 현재 상태 확인 (읽기 전용)
-- ============================================================
SELECT state,
       count(*)                                      AS jobs,
       count(parsed_items)                           AS has_parsed_items,
       count(raw_response)                           AS has_raw_response,
       pg_size_pretty(sum(pg_column_size(parsed_items))::bigint) AS parsed_items_size,
       pg_size_pretty(sum(pg_column_size(raw_response))::bigint) AS raw_response_size
FROM collection_jobs
GROUP BY state
ORDER BY state;

SELECT pg_size_pretty(pg_total_relation_size('collection_jobs')) AS total_before;


-- ============================================================
-- [B] 정리 (한 트랜잭션으로 실행 - 중간에 실패하면 전부 롤백된다)
-- ============================================================
BEGIN;

-- 1) 7일 넘게 저장되지 않은 미리보기는 만료 처리 (아래 2~3번 규칙이 이어서 적용된다)
UPDATE collection_jobs
SET state = 'failed',
    error_title = left(
        CASE WHEN error_title IS NULL THEN '미리보기 만료'
             ELSE error_title || ' / 미리보기 만료' END, 200),
    error_detail = left(
        CASE WHEN error_detail IS NULL THEN '미리보기 후 7일 안에 저장하지 않아 만료되었습니다. 다시 수집해 주세요.'
             ELSE error_detail || E'\n미리보기 후 7일 안에 저장하지 않아 만료되었습니다. 다시 수집해 주세요.' END, 1000)
WHERE state = 'previewed'
  AND requested_at < now() - interval '7 days';

-- 2) 저장이 끝났거나 실패한 job의 parsed_items 비우기 (previewed는 제외)
UPDATE collection_jobs
SET parsed_items = NULL
WHERE state <> 'previewed'
  AND parsed_items IS NOT NULL;

-- 3) raw_response: success는 비우고, 그 외(failed/warning)는 앞 5000자만 남긴다
UPDATE collection_jobs
SET raw_response = NULL
WHERE state = 'success'
  AND raw_response IS NOT NULL;

UPDATE collection_jobs
SET raw_response = left(raw_response, 5000)
WHERE state IN ('failed', 'warning')
  AND length(raw_response) > 5000;

COMMIT;


-- ============================================================
-- [C] 결과 확인 (읽기 전용) - [A]와 비교한다. 이 시점엔 아직 디스크가 줄지 않았다.
-- ============================================================
SELECT state,
       count(*)                                      AS jobs,
       count(parsed_items)                           AS has_parsed_items,
       count(raw_response)                           AS has_raw_response
FROM collection_jobs
GROUP BY state
ORDER BY state;


-- ============================================================
-- [D] 디스크 반환 - 반드시 위와 분리해서 단독으로 실행
--     (UPDATE/DELETE만으로는 파일 크기가 줄지 않는다. 짧게 테이블 잠금이 걸리므로 수집이 없을 때 실행)
-- ============================================================
-- VACUUM FULL collection_jobs;

-- 실행 후 확인:
-- SELECT pg_size_pretty(pg_total_relation_size('collection_jobs')) AS total_after;
