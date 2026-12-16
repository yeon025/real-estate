"""실제 LLM/개발 DB로 평가 세트를 실행한다.

  docker exec real-estate-backend-1 python -m tests.evals.run --name after
  docker exec real-estate-backend-1 python -m tests.evals.run --ids price_1y,purchase_full --name quick
  docker exec real-estate-backend-1 python -m tests.evals.run --name after --baseline before

결과는 tests/evals/results/<name>.json 에 저장된다(문장 품질은 이 파일의 summary/detail을 직접 읽고 판단)."""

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
    ap.add_argument("--baseline", default="")
    ap.add_argument("--concurrency", type=int, default=1, help="Gemini 분당 요청 한도 때문에 기본은 순차 실행")
    args = ap.parse_args()
    cases = [c for c in CASES if not args.ids or c.id in args.ids.split(",")]
    results = await harness.run_all(cases, build_llm, args.concurrency)
    path = harness.save(results, args.name)
    print(harness.summarize(results))
    print(f"\n저장: {path}")
    if args.baseline:
        base = json.loads((harness.RESULTS_DIR / f"{args.baseline}.json").read_text(encoding="utf-8"))
        print("\n[기준선 대비]\n" + harness.compare(base, results))


if __name__ == "__main__":
    asyncio.run(main())
