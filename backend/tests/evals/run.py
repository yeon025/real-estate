"""실제 LLM/개발 DB로 평가 세트를 실행한다.

  docker exec real-estate-backend-1 python -m tests.evals.run --name after
  docker exec real-estate-backend-1 python -m tests.evals.run --ids price_1y,purchase_full --name quick
  docker exec real-estate-backend-1 python -m tests.evals.run --category safety --repeat 3 --name safety
  docker exec real-estate-backend-1 python -m tests.evals.run --repeat 3 --name after --baseline before

결과는 tests/evals/results/<name>.json(원본)과 <name>.md(요약 리포트)에 저장된다.
LLM 출력은 매번 달라서 전후 비교는 --repeat 3 이상으로 돌린 결과끼리 해야 의미가 있다.
(문장 품질은 JSON의 summary/detail을 직접 읽고 판단)"""

import argparse
import asyncio
import json

from app.analysis.llm import build_llm
from tests.evals import harness
from tests.evals.cases import CASES


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="latest")
    ap.add_argument("--ids", default="")
    ap.add_argument("--category", default="", help="price|rent|rate|cause|purchase|edge|safety (쉼표로 여러 개)")
    ap.add_argument("--baseline", default="")
    ap.add_argument("--repeat", type=int, default=1, help="케이스당 반복 실행 횟수")
    ap.add_argument("--threshold", type=float, default=0.2, help="기준선 대비 통과율이 이만큼 이상 달라져야 변화로 본다")
    ap.add_argument("--concurrency", type=int, default=1, help="Gemini 분당 요청 한도 때문에 기본은 순차 실행")
    ap.add_argument("--pause", type=float, default=0.0, help="실행 사이에 쉬는 시간(초). 429 요청 한도 오류를 피할 때 사용")
    args = ap.parse_args()
    ids = set(filter(None, args.ids.split(",")))
    cats = set(filter(None, args.category.split(",")))
    cases = [c for c in CASES if (not ids or c.id in ids) and (not cats or c.category in cats)]
    if not cases:
        raise SystemExit("조건에 맞는 케이스가 없습니다.")
    results = await harness.run_all(cases, build_llm, args.concurrency, args.repeat, args.pause)
    path = harness.save(results, args.name)
    print(harness.summarize(results))
    print(f"\n저장: {path}")
    base = None
    if args.baseline:
        base = json.loads((harness.RESULTS_DIR / f"{args.baseline}.json").read_text(encoding="utf-8"))
        print("\n[기준선 대비]\n" + harness.compare(base, results, args.threshold))
    print(f"리포트: {harness.save_report(harness.report_md(results, args.name, base, args.baseline), args.name)}")


if __name__ == "__main__":
    asyncio.run(main())
