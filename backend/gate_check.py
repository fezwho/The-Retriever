import asyncio
import json
import sys
from pathlib import Path

from app.config import settings
from app.lexical import index
from app.retrieval import retrieve

CALIB = Path("evals/calibration.json")
GOLDEN = Path("evals/golden.jsonl")
MARGIN = 1.0  # required distance between the gate and each score distribution


async def main(save: bool) -> int:
    index.rebuild()
    rows = [json.loads(l) for l in GOLDEN.read_text(encoding="utf-8").splitlines() if l.strip()]
    correct, noise = [], []
    for r in rows:
        if r["type"] == "unanswerable":
            continue  # the gate can't separate these; the prompt and answer eval cover them
        results = await retrieve(r["question"], "hybrid+rerank", 10)
        if not r["pages"]:
            noise.append(results[0]["rerank_score"])
            continue
        hit = next((p for p in results if p["source"] == r["source"] and p["page"] in r["pages"]), None)
        correct.append(hit["rerank_score"] if hit else float("-inf"))

    problems = []
    if CALIB.exists() and not save:
        calibrated = json.loads(CALIB.read_text())
        if calibrated["rerank_model"] != settings.rerank_model:
            problems.append(f"model changed: calibrated on {calibrated['rerank_model']}, running {settings.rerank_model}")
    if max(noise) + MARGIN > settings.rerank_gate:
        problems.append(f"gate {settings.rerank_gate} is too close to noise (max {max(noise):.2f})")
    if settings.rerank_gate > min(correct) - MARGIN:
        problems.append(f"gate {settings.rerank_gate} is too close to correct chunks (min {min(correct):.2f})")

    print(f"noise max {max(noise):.2f} < gate {settings.rerank_gate} < correct min {min(correct):.2f}")
    if save and not problems:
        CALIB.write_text(json.dumps({"rerank_model": settings.rerank_model, "rerank_gate": settings.rerank_gate}))
    for p in problems:
        print("FAIL:", p)
    return 1 if problems else 0


sys.exit(asyncio.run(main("--save" in sys.argv)))