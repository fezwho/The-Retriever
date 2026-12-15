import json
import sys

a, b = (json.load(open(f"evals/runs/answers-{n}.json", encoding="utf-8")) for n in sys.argv[1:3])
print(sum(a[q]["answer"] != b[q]["answer"] for q in a if q in b), "of", len(a), "answers differ")