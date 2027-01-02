"""Checks an answer against the passages it was given. Plain code, no model involved."""

import re
from dataclasses import dataclass, field

FENCE = re.compile(r"```[^\n]*\n(.*?)(?:```|\Z)", re.DOTALL)
INLINE = re.compile(r"`([^`\n]+)`")
CITATION = re.compile(r"\[(\d{1,3}(?:\s*,\s*\d{1,3})*)\]")

# Some models (gpt-oss) cite as \u30104\u3011 or \u30104\u2020L1-L9\u3011 and write look-alike hyphens.
TYPOGRAPHY = str.maketrans({"\u3010": "[", "\u3011": "]", "\u2011": "-", "\u2010": "-", "\u00a0": " ", "\u202f": " "})
LINE_HINT = re.compile(r"\[(\d{1,3})\u2020[^\]\n]*\]")


def normalize(text: str) -> str:
    """Makes model output use plain [n] citations. Works on single tokens too, except for the line hints."""
    return LINE_HINT.sub(r"[\1]", text.translate(TYPOGRAPHY))


@dataclass
class Verdict:
    cited: list[int] = field(default_factory=list)  # passage numbers, in order of first use
    problems: list[str] = field(default_factory=list)  # any entry here rejects the answer
    unsupported: list[str] = field(default_factory=list)  # inline code found in no passage: shown as a warning

    @property
    def ok(self) -> bool:
        return not self.problems


def _lines(code: str) -> list[str]:
    """Indentation and blank lines may differ, since models re-indent snippets. Everything else must match."""
    return [line.strip() for line in code.splitlines() if line.strip()]


def _contains(passage: str, snippet: str) -> bool:
    have, want = _lines(passage), _lines(snippet)
    return any(have[i : i + len(want)] == want for i in range(len(have) - len(want) + 1))


def _squash(text: str) -> str:
    return "".join(text.split())


def verify(answer: str, passages: list[str], paths: list[str] | None = None) -> Verdict:
    """`passages` is what the model saw; passage number n is passages[n - 1], from file paths[n - 1]."""
    verdict = Verdict()
    blocks = FENCE.findall(answer)
    prose = FENCE.sub(" ", answer)
    spans = INLINE.findall(prose)
    prose = INLINE.sub(" ", prose)  # so `items[0]` is not read as a citation

    numbers = [int(n) for group in CITATION.findall(prose) for n in group.split(",")]
    for n in dict.fromkeys(numbers):
        if 1 <= n <= len(passages):
            verdict.cited.append(n)
        else:
            verdict.problems.append(f"cites passage {n}, which does not exist")
    if not numbers:
        verdict.problems.append("has no citation")

    for block in blocks:
        if _lines(block) and not any(_contains(passages[n - 1], block) for n in verdict.cited):
            verdict.problems.append("quotes code that is not in a cited passage")
    # whitespace is ignored here, since a call wrapped over several lines gets quoted on one
    everything = "\n".join(_squash(source) for source in [*passages, *(paths or [])])
    verdict.unsupported = [s for s in dict.fromkeys(spans) if _squash(s) not in everything]
    return verdict
