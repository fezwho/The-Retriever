from run_answer_eval import grade, label_problems, summarize

ASKED = {"id": "a", "file": "x.py", "evidence": "LIMIT = 20", "must": [r"\b20\b", "TooMany"]}
ABSENT = {"id": "b", "absent": "graphql"}


def result(status="answered", answer="", found=True):
    return {"status": status, "answer": answer, "evidence_found": found}


def test_every_fact_is_needed():
    assert grade(ASKED, result(answer="At most 20, then TooManyRedirects.")) == "correct"
    assert grade(ASKED, result(answer="At most 20.")) == "wrong"
    assert grade(ASKED, result("refused")) == "refused"


def test_an_unanswerable_question_must_be_refused():
    assert grade(ABSENT, result("refused")) == "correct"
    assert grade(ABSENT, result(answer="It builds queries with ...")) == "invented"


def test_labels_are_checked_against_the_source():
    assert label_problems([ASKED, ABSENT], {"x.py": "LIMIT = 20\n"}) == []
    problems = label_problems([ASKED, ABSENT], {"x.py": "LIMIT = 30  # GraphQL\n"})
    assert len(problems) == 2


def test_summary_keeps_wrong_and_refused_apart():
    summary = summarize([ASKED, ABSENT], {"a": result("refused", found=False), "b": result(answer="yes")})
    assert (summary["correct"], summary["wrong"], summary["refused"]) == (0, 0, 1)
    assert (summary["evidence_in_passages"], summary["refused_correctly"]) == (0, 0)
