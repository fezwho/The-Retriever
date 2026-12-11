import re
import unicodedata
from rank_bm25 import BM25Okapi

from app import vectorstore

# keeps "22.22", "semi-structured" and "Holec's" as single tokens instead of splitting them
_TOKEN = re.compile(r"\w+(?:[.'-]\w+)*", re.UNICODE)


def tokenize(text: str) -> list[str]:
    # NFKC folds ligatures and compatibility characters; then unify curly apostrophes
    text = unicodedata.normalize("NFKC", text).replace("’", "'").replace("‘", "'")
    return _TOKEN.findall(text.lower())


class LexicalIndex:
    def __init__(self) -> None:
        self._state: tuple[list[dict], BM25Okapi | None] = ([], None)

    def rebuild(self) -> None:
        payloads = vectorstore.all_payloads()
        bm25 = BM25Okapi([tokenize(p["text"]) for p in payloads]) if payloads else None
        self._state = (payloads, bm25)  # one assignment: a concurrent search sees old or new, never a mix

    def search(self, query: str, k: int) -> list[tuple[float, dict]]:
        payloads, bm25 = self._state
        if bm25 is None:
            return []
        scores = bm25.get_scores(tokenize(query))
        top = sorted(range(len(scores)), key=scores.__getitem__, reverse=True)[:k]
        return [(float(scores[i]), payloads[i]) for i in top if scores[i] > 0]


index = LexicalIndex()