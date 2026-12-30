import pytest

from build_code_eval import pick
from compare_runs import differences
from run_code_eval import file_rank, summarize

EXISTING = {"httpx/_client.py", "httpx/_models.py", "tests/test_client.py", "README.md"}


def test_pick_keeps_source_files_and_drops_the_pr_number():
    row = pick("Fix redirect handling for relative URLs (#123)", ["httpx/_client.py", "tests/test_client.py"], EXISTING)
    assert row == {
        "query": "Fix redirect handling for relative URLs",
        "files": ["httpx/_client.py"],
        "has_identifier": False,
    }


@pytest.mark.parametrize(
    ("subject", "changed"),
    [
        ("Fix typo", ["httpx/_client.py"]),  # too short to be a question
        ("Bump httpcore to the latest minor version", ["httpx/_client.py"]),
        ("Improve the documentation of the client", ["README.md"]),  # no source file
        ("Rename the decoder module to something else", ["httpx/_gone.py"]),  # no longer exists
        ("Reformat every module in the whole project", ["httpx/_client.py"] + [f"docs/{i}.md" for i in range(15)]),
    ],
)
def test_pick_rejects_poor_questions(subject, changed):
    assert pick(subject, changed, EXISTING) is None


@pytest.mark.parametrize("text", ["raise_for_status", "AsyncClient", "Response.json", "`auth`", "close()"])
def test_identifiers_are_flagged(text):
    assert pick(f"Fix a problem with {text} on slow networks", ["httpx/_client.py"], EXISTING)["has_identifier"]


def test_rank_counts_distinct_files_not_chunks():
    hits = [{"path": p} for p in ["a.py", "a.py", "a.py", "b.py", "c.py"]]
    assert file_rank(hits, {"b.py", "c.py"}) == 2
    assert file_rank(hits, {"z.py"}) is None


def test_summary_metrics():
    s = summarize([1, 4, None, 10])
    assert (s["hit@1"], s["hit@3"], s["hit@5"], s["hit@10"]) == (0.25, 0.25, 0.5, 0.75)
    assert s["mrr@10"] == pytest.approx((1 + 0.25 + 0.1) / 4)


def test_compare_lists_biggest_gains_first_and_rejects_other_evals():
    def run(ranks, commit="c1"):
        return {"eval": "e", "commit": commit, "ranks": [{"query": q, "hybrid": r} for q, r in ranks.items()]}

    a, b = run({"q1": 1, "q2": None, "q3": 2}), run({"q1": 3, "q2": 1, "q3": 2})
    assert differences(a, b, "hybrid") == [("q2", None, 1), ("q1", 1, 3)]
    with pytest.raises(ValueError):
        differences(a, run({"q1": 1}, commit="c2"), "hybrid")
