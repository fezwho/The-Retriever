import asyncio
import json
import re
import statistics
import sys
import time
import unicodedata
from pathlib import Path

from app import agent, rag
from app.lexical import index

AGENT = "--agent" in sys.argv
REFUSALS = ("i don't know based on the provided documents", "i couldn't find anything relevant")
SOFT = re.compile(r"do(es)? not (contain|mention|provide|specify|include)|no information")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).replace("’", "'").replace("‘", "'")
    return re.sub(r"\s+", " ", s.lower()).strip()


def contains_answer(target: str | list[str], text: str) -> bool:
    targets = [target] if isinstance(target, str) else target
    return any(norm(t) in norm(text) for t in targets)


def classify(text: str) -> str:
    t = norm(text).rstrip(".")
    if any(t.startswith(p) for p in REFUSALS) and len(t) < 120:
        return "refusal"
    if any(p in t for p in REFUSALS):
        return "mixed"  # answers and refuses in the same reply
    if SOFT.search(t) and len(t) < 300:
        return "soft_refusal"
    return "answer"


def unsupported_quotes(text: str, sources: list[dict]) -> list[str]:
    quotes = re.findall(r'["“]([^"”]{25,})["”]', text)
    corpus = norm(" ".join(s["text"] for s in sources))
    return [q for q in quotes if norm(q).strip(" .…") not in corpus]


async def main(label: str) -> None:
    index.rebuild()
    rows = [json.loads(l) for l in Path("evals/golden.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    tally = {"correct": [], "refusal_ok": [], "refusal_soft_ok": [], "cite_in_range": [], "quotes_supported": []}
    times = []
    mixed, saved = 0, {}
    for r in rows:
        expect_refusal = r["type"] == "unanswerable" or not r["pages"]
        if not expect_refusal and "answer_contains" not in r:
            continue
        t0 = time.perf_counter()
        text, sources = await (agent.answer(r["question"]) if AGENT else rag.answer(r["question"]))
        times.append(time.perf_counter() - t0)
        kind = classify(text)
        mixed += kind == "mixed"
        saved[r["question"]] = {"kind": kind, "answer": text}
        if expect_refusal:
            tally["refusal_ok"].append(kind == "refusal")
            tally["refusal_soft_ok"].append(kind in ("refusal", "soft_refusal"))
            if kind != "refusal":
                print(f"\n[{r['type']}] expected refusal, got {kind}: {r['question']}\n  {text[:300]!r}")
            continue
        ok = kind == "answer" and contains_answer(r["answer_contains"], text)
        cited = [int(n) for n in re.findall(r"\[(\d+)\]", text)]
        bad = unsupported_quotes(text, sources)
        tally["correct"].append(ok)
        tally["cite_in_range"].append(bool(cited) and all(1 <= n <= len(sources) for n in cited))
        tally["quotes_supported"].append(not bad)
        if not ok or bad:
            print(f"\n[{r['type']}] {kind} | {r['question']}\n  target: {r['answer_contains']}\n  answer: {text[:300]!r}\n  unsupported quotes: {bad}")
    print()
    for name, vals in tally.items():
        print(f"{name}: {sum(vals)}/{len(vals)}")
    print(f"mixed answer+refusal replies: {mixed}")
    print(f"seconds per question: mean {statistics.mean(times):.1f}, median {statistics.median(times):.1f}")
    Path("evals/runs").mkdir(parents=True, exist_ok=True)
    Path(f"evals/runs/answers-{label}.json").write_text(json.dumps(saved, indent=1), encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "run"))