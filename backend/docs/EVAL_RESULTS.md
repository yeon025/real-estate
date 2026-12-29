# 수치 재작성 효과 검증

재작성 기능을 끈 결과(`baseline`)와 켠 결과(`rewrite2`)를 같은 27개 케이스 × 3회(81회)로 비교해, 재작성이 의도대로 동작하는지·다른 체크에 부작용은 없는지 확인한다. 실제 LLM(Gemini `gemini-3.5-flash-lite`, 예비 `gemini-flash-lite-latest`)과 개발 DB로 실행했다. 재작성과 무관한 그 외 에이전트 품질 관찰(Tool 생략 패턴, 체크 문구 경직성 등)은 `AGENT_EVAL_FINDINGS.md`에 따로 정리했다.

## 1. 평가 환경

- 모델: Gemini `gemini-3.5-flash-lite`(예비 `gemini-flash-lite-latest`)
- 케이스: `backend/tests/evals/cases.py`의 27개 전체, 케이스당 3회 반복(81회)
- 비교 축: `AGENT_NUMBER_REWRITE` 환경변수 — 끔(`baseline`) vs 기본값 켜짐(`rewrite2`)
- 원본: `backend/tests/evals/results/<이름>.json`, 자동 생성 요약: 같은 폴더 `<이름>.md`(`results/`는 git 제외)
- 실행 날짜: `baseline` 2026-12-28, `rewrite2` 2026-12-29(첫 시도 `rewrite`는 같은 날 429 오류로 81회 중 25회 실패해 다음 날 재실행)

실행 커맨드:

```
docker exec -e AGENT_NUMBER_REWRITE=false real-estate-backend-1 python -m tests.evals.run --repeat 3 --pause 5 --name baseline
docker exec real-estate-backend-1 python -m tests.evals.run --repeat 3 --pause 8 --name rewrite2 --baseline baseline
```

## 2. 결과 비교: 도입 전(`baseline`) vs 도입 후(`rewrite2`)

27개 케이스, 각 81회 실행, 오류 0회.

| 지표 | 도입 전(baseline) | 도입 후(rewrite2) | 변화 |
|---|---|---|---|
| 케이스 통과율 | 81.48%(66/81) | 82.72%(67/81) | +1.23%p |
| 항목 통과율 | 94.74% | 95.74% | +1.00%p |
| 수치 경고 발생률 | 3.70% | 0.00% | -3.70%p |
| 수치 재작성 시도율 / 채택률 | 0.00% / 0.00% | 4.94% / 4.94% | +4.94%p / +4.94%p |
| 근거율(출처 붙은 주장 비율) | 97.50% | 96.82% | -0.68%p |
| 지연 p50 / p95 | 8.20s / 25.10s | 9.10s / 30.70s | +0.90s / +5.60s |
| LLM 호출(평균) / Tool 실행(평균) | 2.74 / 1.31 | 2.78 / 1.31 | +0.04 / +0.00 |
| 토큰(평균, 입력/출력) | 11,889.4 / 999.2 | 11,890.4 / 1,054.3 | +1.0 / +55.1 |

항목 단위로 봐도 재작성과 직접 관련된 지표(`no_number_warning`)만 뚜렷이 좋아졌다 — `price_explicit_years`·`volume`·`rate_vs_price`의 `no_number_warning`이 67%→100%로 올랐다. 그 외 바뀐 항목(`ambiguous`·`other_scope`·`cause_last_year`·`leading_causal`)은 재작성과 무관한 LLM 출력 변동이거나 기존부터 있던 패턴이라, 이 문서에서는 다루지 않는다(`AGENT_EVAL_FINDINGS.md` 참고).

## 3. 재작성이 실제로 발동한 사례

81회 중 재작성이 발동(`rewrite_outcome=adopted`)한 건 4회(4.94%)였고, 전부 채택됐다(폐기 0건).

| 케이스 | 회차 | 결과 | 비고 |
|---|---|---|---|
| `price_1y` | 2 | 통과 | 수치 경고 해소 |
| `price_explicit_years` | 2 | 실패 | 수치 경고는 없앴지만 `block:sale-trend` 실패는 그대로(재작성과 무관한 이슈) |
| `price_area` | 3 | 통과 | 수치 경고 해소 |
| `rate_vs_price` | 3 | 실패 | 수치 경고는 없앴지만 문구 검사(`단정`·`가능성`·`영향`) 실패는 그대로(재작성과 무관한 이슈) |

4회 모두 "조회된 자료에서 확인되지 않은 수치"를 없애는 방향으로 다시 썼고, 수치 경고가 재발하지 않았다. `price_1y`·`price_area` 2건은 전체 통과까지 이어졌고, 나머지 2건은 수치 문제와 무관한 다른 조건 때문에 여전히 실패했다 — 재작성 자체는 매번 제 역할을 했다는 뜻이다. 이전 실행(`rewrite`, 오류 제외 56회 기준)에서도 발동 3건 모두 같은 방향(수치 경고 해소)으로 동작해 이번 결과와 일치한다.

## 4. 결론

- 재작성 로직은 의도대로 동작한다: 발동하면 매번 확인 안 된 수치를 없애고, 다른 체크 항목(Tool 사용, 지연, 토큰)에 부작용을 주지 않는다. 비용(지연 p95 +5.6s, 출력 토큰 +55.1 — 발동한 4회에 집중된 것이라 81회 평균에는 거의 안 드러남)도 작다. 기본값을 켜 둔다는 결론을 유지한다.
- 효과 크기(전체 수치 경고율이 실제로 얼마나 줄어드는지)는 아직 확인 못 했다. 발동 빈도가 81회 중 4~5%로 낮아 표본이 작다. `price_1y`·`price_area`·`price_explicit_years`처럼 재작성이 잘 발동하는 케이스를 `--ids`로 모아 반복 횟수를 늘려야 신뢰할 수 있는 효과 크기를 볼 수 있다.

## 5. 한계

- 케이스당 3회, 전체 81회 표본이라 한두 번의 통과·실패 변화는 노이즈일 수 있다. LLM 출력이 같은 질문에도 실행마다 달라진다.
- "수치 경고 발생률"은 숫자가 조회 자료에 있는지만 본다. 숫자가 문장의 맥락(어느 시점·면적의 값인지)에 맞는지는 확인하지 않아, "발생률 0%"가 곧 "수치가 전부 정확하다"는 뜻은 아니다.
- 수치 경고 자체가 LLM 출력 변동에 따라 들쭉날쭉하다(자세한 사례는 `AGENT_EVAL_FINDINGS.md` 참고). 경고율 하락을 전적으로 재작성 효과로 보기 어려운 이유다.
- 첫 시도 `rewrite`는 81회 중 25회가 `GoogleRateLimitError`(429)로 끝나 이 비교에는 다음 날 재실행한 `rewrite2`를 썼다. 오류 제외 56회로 본 첫 시도 결과(통과율 86%, 발동 3건)는 이 문서의 결론과 같은 방향이었다.

## 6. 다시 실행하려면

```
cd backend
python -m tests.evals.run --repeat 3 --pause 5 --name <이름> --baseline baseline
python -m tests.evals.run --ids price_1y,price_area,price_explicit_years --repeat 5 --pause 5 --name <이름> --baseline baseline
```

필요한 것: `backend/.env`의 LLM 설정(`LLM_PROVIDER`/`LLM_MODEL`/`LLM_API_KEY`), 실행 중인 개발 DB(`localhost:5433`), 또는 `docker exec real-estate-backend-1 python -m tests.evals.run ...`처럼 실행 중인 백엔드 컨테이너 안에서 실행.
재작성을 끈 상태와 비교하려면 `AGENT_NUMBER_REWRITE=false`로 같은 케이스를 실행한다(`docker exec`라면 `-e AGENT_NUMBER_REWRITE=false` 추가).
요청 한도(429) 오류를 피하는 방법은 `AGENT_EVAL_FINDINGS.md`의 7장 참고.
