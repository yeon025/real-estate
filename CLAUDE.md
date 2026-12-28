# CLAUDE.md

이 저장소의 `backend/docs/DATABASE.md`와 `API_SPEC.md`는 항목이 고정된 문서다. 아래 목록에 없는 내용(변경 이유, 마이그레이션 배경, 예시 데이터, 프론트/백엔드 코드·구현 설명 등)은 적지 않는다.

스키마(테이블/컬럼/제약)나 엔드포인트가 바뀌면 같은 커밋에서 해당 문서도 갱신한다.

## backend/docs/DATABASE.md — 작성 항목

- 테이블 관계 그림 (Mermaid ERD)
- 테이블별: 설명 한 줄 + 컬럼 표(`컬럼 | 타입 | 설명`)
- 유니크 제약
- 인덱스

## API_SPEC.md — 작성 항목

- 프론트엔드 페이지 경로
- API 경로
- Query
- Body
- Response
- 외부 공식 API 연동 테스트 패스스루 (고정된 응답 스키마가 없는 엔드포인트): Query/Body/Response 대신 `경로 | 외부 API | 기본 Query` 표로 작성

응답 본문 코드 블럭은 적당한 줄바꿈을 넣어 작성한다 — 한 줄로 압축하지 않는다.
