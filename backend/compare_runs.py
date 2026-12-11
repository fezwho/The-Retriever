import json
import sys
from pathlib import Path

a, b = (json.loads(Path(f"evals/runs/{n}.json").read_text(encoding="utf-8")) for n in sys.argv[1:3])
diff = [(q, a[q], b[q]) for q in a if q in b and a[q] != b[q]]
print(f"{len(diff)} of {len(a)} questions differ between {sys.argv[1]} and {sys.argv[2]}\n")
for q, ra, rb in diff:
    print(f"{sys.argv[1]}={ra}  {sys.argv[2]}={rb}  {q}")