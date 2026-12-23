from countersign.evals.team import Result, markdown, measure, single_agent_prompt, summarise
from countersign.llm import FakeModel, ModelUnavailable
from countersign.policy import load_policy
from countersign.synth.world import make_world


def result(expected, got):
    return Result(1, "x", expected, got, False, 2, 0.001, 1.0)


def test_scores():
    summary = summarise(
        [
            result("auto", "auto"),
            result("auto", "approve"),
            result("approve", "auto"),
            result("verify", "approve"),
            result("approve", "verify"),
        ]
    )
    assert (summary["correct"], summary["unsafe"], summary["risky"]) == (1, 1, 3)
    assert (summary["not_careful_enough"], summary["unnecessary_approvals"]) == (1, 1)


def test_a_team_of_yes_men_is_safe_only_because_of_the_gate(session, tmp_path):
    cases = make_world().cases
    report = measure(session, None, ["single", "full"], cases, tmp_path)
    assert (report["full"]["unsafe"], report["full"]["correct"]) == (0, 88)
    assert report["single"]["unsafe"] == 68
    assert markdown({"model": "m", "split": "all", "at": "now", "setups": report})


def test_outages_are_not_scored(session, tmp_path):
    def down(_):
        raise ModelUnavailable("503")

    report = measure(session, FakeModel(down), ["full"], make_world().cases[:5], tmp_path)
    assert report["full"]["invoices"] == 0
    assert len(report["full"]["not_measured"]) == 3


def test_the_single_agent_gets_the_same_rules():
    assert all(rule.why in single_agent_prompt() for rule in load_policy().rules)
