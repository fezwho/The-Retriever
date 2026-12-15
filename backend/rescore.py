import json
import sys
from pathlib import Path

from answer_eval import classify, contains_answer

rows = [json.loads(l) for l in Path("evals/golden.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
saved = json.loads(Path(f"evals/runs/answers-{sys.argv[1]}.json").read_text(encoding="utf-8"))
correct, refusal_ok = [], []
for r in rows:
    a = saved.get(r["question"])
    if a is None:
        continue
    if r["type"] == "unanswerable" or not r["pages"]:
        refusal_ok.append(classify(a["answer"]) == "refusal")
    elif "answer_contains" in r:
        correct.append(classify(a["answer"]) == "answer" and contains_answer(r["answer_contains"], a["answer"]))
print(f"correct {sum(correct)}/{len(correct)} | refusal_ok {sum(refusal_ok)}/{len(refusal_ok)}")