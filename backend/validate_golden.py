import json
import re
from pathlib import Path

from app import vectorstore


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower()).strip()


payloads = vectorstore.all_payloads()
rows = [json.loads(l) for l in Path("evals/golden.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
bad = 0
for r in rows:
    if not r["pages"]:
        continue
    ev = norm(r.get("evidence", ""))
    if not ev:
        print(f"NO EVIDENCE: {r['question']}")
        bad += 1
        continue
    found = {p["page"] for p in payloads if p["source"] == r["source"] and ev in norm(p["text"])}
    if not found & set(r["pages"]):
        print(f"LABEL MISMATCH: labeled {r['pages']}, evidence found on {sorted(found) or 'no page'}: {r['question']}")
        bad += 1
    targets = r.get("answer_contains")
    if targets and not r.get("derived"):
        targets = [targets] if isinstance(targets, str) else targets
        page_text = norm(" ".join(
            p["text"] for p in payloads if p["source"] == r["source"] and p["page"] in r["pages"]
        ))
        if not any(norm(t) in page_text for t in targets):
            print(f"ANSWER NOT ON LABELED PAGES: {targets} | {r['question']}")
            bad += 1
print(f"\n{bad} problem(s) in {len(rows)} rows")