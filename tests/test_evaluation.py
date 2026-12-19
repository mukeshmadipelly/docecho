import json
from pathlib import Path

import pytest

from docecho.guardrails import ABSTAIN
from evals.retrieval import fixtures
from evals.run import grade, rescore, summarize


@pytest.mark.parametrize("expected,answer,passed", [
    (True, ABSTAIN, True), (False, ABSTAIN, False),
    (True, "Invented [1]", False), (True, ABSTAIN + " Actually, 12.", False),
])
def test_refusal_rules_skip_model(expected, answer, passed):
    verdict = grade(None, "unused", dict(expected_abstention=expected, answer=answer))
    assert verdict["method"] == "rule" and verdict["correct"] is passed


def test_refusals_and_model_grades_have_separate_denominators():
    case = dict(id="a", question="Which?", reference="A", source=["a.txt"])
    refusal = dict(case, id="b", source=[], abstain=True, reference="Decline")
    rows = [dict(c, answer=a, steps=["Hybrid search"], sources=[{"name":"a.txt"}], seconds=1,
                 judge={"correct":True,"grounded":True,"reason":"supported"})
            for c, a in [(case,"A [1]"), (refusal,ABSTAIN)]]
    rows[1]["judge"]["correct"] = False
    summary = summarize(rescore(rows, [case,refusal]))
    assert summary["judge_pass"] == "1/1" and summary["combined_pass"] == "2/2"
    rows[1]["sources"].append({"name":"private.txt"})
    assert summarize(rescore(rows, [case,refusal]))["combined_pass"] == "1/2"
    with pytest.raises(ValueError):
        rescore(rows, [dict(case, question="Changed"),refusal])


def test_benchmark_cases():
    cases = json.loads((Path(__file__).parents[1]/"evals"/"golden.json").read_text())
    docs, probes = fixtures()
    assert len(cases) == 10
    assert len({q for _,_,q,_ in probes}) == len(probes) == 90
    assert all(name in docs and value for *_, expected in probes for name, value in expected)
