-- 재건축 단지 주소 오매칭 정리 (일회성, Supabase SQL Editor에서 실행)
--
-- 배경: K-apt 단지상세(complex_info)가 재건축된 신축 단지의 address를 철거된 구단지의
-- 옛 지번 그대로 등록해 둔 경우가 있다(예: 고덕그라시움 address가 실거래가 지번 "693"이 아니라
-- 철거된 고덕주공2단지의 옛 지번으로 돼 있던 사례). app/collection/matching.py의
-- match_complex_id가 이 주소를 그대로 믿고 구건물의 과거 실거래가를 신축 단지의 complex_id에
-- 연결해 버려, 단지 상세/면적 목록에 실제로 없는 면적·거래가 섞여 나왔다.
--
-- 코드 쪽은 이미 고쳤다(거래의 준공연도와 매칭된 단지의 공식 준공일이 10년 넘게 차이 나면
-- 주소 매칭을 버리고 이름 매칭으로 넘어감) - 이 스크립트는 그 수정 이전에 이미 잘못 연결되어
-- 저장된 기존 행만 한 번 풀어준다.
--
-- 주의: 아래 진단 조건(준공연도 10년 초과 차이)은 휴리스틱이다. 같은 단지 안에서 나중에
-- 지어진 동/임대동이 섞여 있는 정상 케이스(예: 중계주공3단지의 영구임대 - apt_seq
-- '11350-2174')도 걸릴 수 있으므로, [B]에서 명시적으로 제외했다. 운영 DB에 적용하기 전에
-- [A] 결과를 반드시 먼저 눈으로 확인할 것.
--
-- 실행 순서: [A] 대상 확인(읽기 전용) -> [B] 정리(트랜잭션) -> [C] 결과 확인
-- 정리 후에는 영향받은 시군구에 대해 관리자 화면에서 "재매칭"을 한 번 돌려, 이름 매칭으로
-- 다시 연결될 수 있는 행(예: 신축 단지 자신의 거래가 이름이 같아 다시 붙는 경우)을 채운다.


-- ============================================================
-- [A] 대상 확인 (읽기 전용) - 거래(apartments)의 준공연도와 현재 연결된 단지의 공식
--     준공일(built_date) 연도 차이가 10년을 넘는 행을 모두 보여준다.
-- ============================================================
SELECT a.id            AS apartment_id,
       a.apt_seq,
       a.complex_id,
       c.name          AS complex_name,
       c.built_date,
       a.apt_nm,
       a.build_year,
       a.umd_nm,
       a.jibun,
       EXTRACT(YEAR FROM c.built_date)::int - a.build_year AS year_gap
FROM apartments a
JOIN complexes c ON c.kapt_code = a.complex_id
WHERE a.build_year IS NOT NULL
  AND c.built_date IS NOT NULL
  AND ABS(EXTRACT(YEAR FROM c.built_date)::int - a.build_year) > 10
ORDER BY c.name, a.apt_nm;


-- ============================================================
-- [B] 정리 (한 트랜잭션으로 실행 - 중간에 실패하면 전부 롤백된다)
--     [A]와 같은 조건으로 complex_id만 NULL로 되돌린다. 거래 데이터 자체는 건드리지 않는다.
-- ============================================================
BEGIN;

UPDATE apartments a
SET complex_id = NULL
FROM complexes c
WHERE c.kapt_code = a.complex_id
  AND a.build_year IS NOT NULL
  AND c.built_date IS NOT NULL
  AND ABS(EXTRACT(YEAR FROM c.built_date)::int - a.build_year) > 10
  -- 중계주공3단지 영구임대(같은 단지 내 후발 동, 재건축 오매칭이 아님) - 풀지 않음
  AND a.apt_seq <> '11350-2174';

COMMIT;


-- ============================================================
-- [C] 결과 확인 (읽기 전용) - [B] 조건에 해당하는 행이 더 이상 없어야 한다
--     (단, [B]에서 명시적으로 제외한 apt_seq는 여전히 남아 있는 것이 정상)
-- ============================================================
SELECT a.id, a.apt_seq, a.complex_id, a.apt_nm, a.build_year
FROM apartments a
JOIN complexes c ON c.kapt_code = a.complex_id
WHERE a.build_year IS NOT NULL
  AND c.built_date IS NOT NULL
  AND ABS(EXTRACT(YEAR FROM c.built_date)::int - a.build_year) > 10
ORDER BY a.id;
