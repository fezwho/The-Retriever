import pytest

from app.citations import normalize, verify

PASSAGES = [
    "def add(a, b):\n    total = a + b\n    return total",
    "class Client:\n    def close(self):\n        self._state = CLOSED",
]


def test_valid_answer_lists_passages_in_order_of_use():
    v = verify("`close` marks the client closed [2]. Sums use `add` [1, 2].", PASSAGES)
    assert v.ok and v.cited == [2, 1] and v.unsupported == []


@pytest.mark.parametrize("text", ["It adds numbers.", "It adds numbers `x[1]`.", "```\ntotal = a + b\n```"])
def test_an_answer_without_a_citation_is_rejected(text):
    assert not verify(text, PASSAGES).ok  # an index inside code is not a citation


@pytest.mark.parametrize("n", [0, 3, 99])
def test_citing_a_passage_that_does_not_exist_is_rejected(n):
    v = verify(f"True [1], and also this [{n}].", PASSAGES)
    assert v.cited == [1] and v.problems == [f"cites passage {n}, which does not exist"]


def test_quoted_code_may_be_reindented_but_not_changed():
    assert verify("It sums [1]:\n```python\ntotal = a + b\n\nreturn total\n```", PASSAGES).ok
    assert not verify("It sums [1]:\n```python\ntotal = a - b\n```", PASSAGES).ok


def test_quoted_code_must_come_from_a_cited_passage():
    assert not verify("See [2]:\n```\ntotal = a + b\n```", PASSAGES).ok


def test_skipping_lines_inside_a_quote_is_rejected():
    assert not verify("See [1]:\n```\ndef add(a, b):\nreturn total\n```", PASSAGES).ok


def test_an_unclosed_code_block_is_still_checked():
    assert not verify("See [1]:\n```\nimport os; os.remove('x')", PASSAGES).ok


def test_unknown_inline_code_is_a_warning_not_a_rejection():
    v = verify("Call `add` or `subtract` [1].", PASSAGES)
    assert v.ok and v.unsupported == ["subtract"]


def test_other_citation_styles_are_normalized():
    # real output of gpt-oss-120b, which was refused before this
    draft = "\u2026adds the `Authorization` header to the request\u30101\u3011. Parsed first\u30102\u2020L3-L9\u3011."
    text = normalize(draft)
    assert text.endswith("the request[1]. Parsed first[2].")
    assert verify(text, PASSAGES).cited == [1, 2]


def test_a_file_path_is_not_an_unknown_name():
    assert verify("Defined in `app/x.py` [1].", PASSAGES, ["app/x.py", "app/y.py"]).unsupported == []


def test_a_call_wrapped_over_lines_is_not_an_unknown_name():
    passage = "x = self._build(\n    request, self._last\n)"
    assert verify("Calls `_build(request, self._last)` [1].", [passage]).unsupported == []
    assert verify("Calls `_build(response)` [1].", [passage]).unsupported == ["_build(response)"]
