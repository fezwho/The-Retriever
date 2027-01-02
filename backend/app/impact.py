"""Which files does an issue or pull request text most likely concern? Search only, no language model."""

import re

from app.codeindex import RepoIndex

CHUNKS = 60  # several chunks share a file, so fetch enough for a useful number of files
FILES, SYMBOLS = 10, 4
NOT_SOURCE = re.compile(
    r"(^|/)(tests?|__tests__|docs?)/|(^|/)test_[^/]*$|\.(test|spec)\.\w+$|\.(mdx?|rst|txt|toml|ya?ml|json|html|css)$",
    re.IGNORECASE,
)


def is_source(path: str) -> bool:
    return NOT_SOURCE.search(path) is None


def named_paths(text: str, paths: list[str]) -> set[str]:
    """Files the text names itself, by name or path, as a traceback does."""
    words = {w.strip(".") for w in re.split(r"[^\w./-]+", text.replace("\\", "/"))}
    found = set()
    for word in words:
        # `_client.py` and `site-packages/httpx/_client.py` both name httpx/_client.py, `other/_client.py` does not
        matches = [p for p in paths if p == word or p.endswith("/" + word) or word.endswith("/" + p)]
        if len(matches) == 1:  # a bare `__init__.py` says nothing about which one is meant
            found.add(matches[0])
    return found


def group(hits: list[dict], named: set[str]) -> list[dict]:
    """Files in order of their best chunk. On 120 httpx commits no alternative beat this (see DECISIONS.md)."""
    files: dict[str, dict] = {}
    for hit in hits:
        path = hit["path"]
        entry = files.setdefault(path, {"path": path, "score": hit["score"], "named": path in named, "symbols": []})
        known = {s["name"] for s in entry["symbols"]}
        if hit["symbol"] and not hit["symbol"].startswith("<") and hit["symbol"] not in known:
            entry["symbols"].append(
                {"name": hit["symbol"], "start_line": hit["start_line"], "end_line": hit["end_line"]}
            )
    ranked = list(files.values())
    kept = ranked[:FILES] + [f for f in ranked[FILES:] if f["named"]]
    # a file named in the text must be listed even when search missed it
    kept += [{"path": p, "score": 0.0, "named": True, "symbols": []} for p in sorted(named - files.keys())]
    for entry in kept:
        entry["symbols"] = entry["symbols"][:SYMBOLS]
    return kept


async def find(repo_id: str, text: str, paths: list[str]) -> dict[str, list[dict]]:
    hits = await RepoIndex(repo_id).search(text, "hybrid", k=CHUNKS)
    named = named_paths(text, paths)
    return {
        "source": group([h for h in hits if is_source(h["path"])], {p for p in named if is_source(p)}),
        "other": group([h for h in hits if not is_source(h["path"])], {p for p in named if not is_source(p)}),
    }
