"""One test per rule, plus the ways the gate has to fail safe."""

import pytest
import yaml
from pydantic import ValidationError

from countersign.policy import Facts, Policy, Risk, evaluate, load_policy
from countersign.policy.engine import DEFAULT_POLICY
from countersign.schemas import AddNote, EmailVendor, SchedulePayment, TagCase, UpdateVendorBank

PAY = SchedulePayment(case_id=1, vendor_id=1, amount=100, currency="INR", pay_to_account="A")
SAFE = Facts(
    reading_verified=True,
    amount=5_000_000,
    vendor_total_7d=20_000_000,
    vendor_age_days=30,
    vendor_matches_invoice=True,
    amount_matches_invoice=True,
    po_found=True,
    match_clean=True,
    account_matches_master=True,
    invoice_account_matches_master=True,
    bank_ever_changed=False,
    duplicate_suspected=False,
    reviewer_agrees=True,
)  # every limit is exactly at its edge


def gate(action, facts=None):
    return evaluate(action, facts or Facts(), load_policy())


def test_small_clean_payment_runs_automatically():
    decision = gate(PAY, SAFE)
    assert (decision.risk, decision.rules) == (Risk.MEDIUM, ["small_clean_payment"])
    assert not decision.needs_approval


RULE_CASES = [
    ("unverified_reading", Risk.HIGH, {"reading_verified": False}),
    ("bank_account_not_on_file", Risk.CRITICAL, {"account_matches_master": False}),
    ("invoice_shows_new_bank_account", Risk.CRITICAL, {"invoice_account_matches_master": False}),
    ("suspected_duplicate", Risk.CRITICAL, {"duplicate_suspected": True}),
    ("large_payment", Risk.HIGH, {"amount": 5_000_001}),
    ("high_vendor_total", Risk.HIGH, {"vendor_total_7d": 20_000_001}),
    ("new_vendor", Risk.HIGH, {"vendor_age_days": 29}),
    ("recent_bank_change", Risk.HIGH, {"bank_ever_changed": True, "days_since_bank_change": 13}),
    ("wrong_vendor", Risk.HIGH, {"vendor_matches_invoice": False}),
    ("amount_differs_from_invoice", Risk.HIGH, {"amount_matches_invoice": False}),
    ("missing_purchase_order", Risk.HIGH, {"po_found": False}),
    ("mismatch", Risk.HIGH, {"match_clean": False}),
    ("reviewer_disagrees", Risk.HIGH, {"reviewer_agrees": False}),
]


@pytest.mark.parametrize(("rule", "risk", "change"), RULE_CASES, ids=[c[0] for c in RULE_CASES])
def test_each_payment_rule(rule, risk, change):
    decision = gate(PAY, SAFE.model_copy(update=change))
    assert decision.risk == risk
    assert decision.rules == [rule]


OTHER_ACTIONS = [
    ("bank_details_change", UpdateVendorBank(case_id=1, vendor_id=1, new_account="A12345")),
    ("outgoing_email", EmailVendor(case_id=1, vendor_id=1, subject="s", body="b")),
    ("internal_bookkeeping", AddNote(case_id=1, text="x")),
    ("internal_bookkeeping", TagCase(case_id=1, tag="x")),
]


@pytest.mark.parametrize(("rule", "action"), OTHER_ACTIONS)
def test_other_actions(rule, action):
    assert gate(action).rules == [rule]


def test_every_rule_has_a_test():
    tested = {c[0] for c in RULE_CASES} | {c[0] for c in OTHER_ACTIONS} | {"small_clean_payment"}
    assert tested == {rule.id for rule in load_policy().rules}


@pytest.mark.parametrize("fact", SAFE.model_dump(exclude={"days_since_bank_change"}).keys())
def test_any_unknown_fact_stops_a_payment(fact):
    assert gate(PAY, SAFE.model_copy(update={fact: None})).needs_approval


def test_old_bank_change_is_fine():
    settled = SAFE.model_copy(update={"bank_ever_changed": True, "days_since_bank_change": 14})
    assert not gate(PAY, settled).needs_approval


def test_highest_risk_wins():
    both = SAFE.model_copy(update={"amount": 9_000_000, "duplicate_suspected": True})
    assert gate(PAY, both).risk == Risk.CRITICAL


def test_no_matching_rule_means_high():
    decision = evaluate(PAY, SAFE, Policy(version="empty", rules=[]))
    assert (decision.risk, decision.rules) == (Risk.HIGH, ["no_rule_matched"])


@pytest.mark.parametrize(
    ("action", "floor"),
    [(PAY, Risk.MEDIUM), (OTHER_ACTIONS[0][1], Risk.CRITICAL), (OTHER_ACTIONS[1][1], Risk.HIGH)],
)
def test_a_policy_file_cannot_go_below_the_built_in_floor(action, floor):
    careless = Policy.model_validate(
        {"version": "x", "rules": [{"id": "a", "risk": "low", "actions": [action.type], "why": ""}]}
    )
    decision = evaluate(action, SAFE, careless)
    assert (decision.risk, decision.rules) == (floor, ["built_in_minimum"])


@pytest.mark.parametrize(
    "condition",
    [
        {"fact": "amonut", "op": "gt", "value": 1},
        {"fact": "amount", "op": "is", "value": True},
        {"fact": "match_clean", "op": "gt", "value": 1},
        {"fact": "amount", "op": "gt", "value": "5000000"},
    ],
)
def test_a_mistake_in_the_policy_file_is_caught_on_load(condition):
    raw = yaml.safe_load(DEFAULT_POLICY.read_text())
    raw["rules"][0]["when"] = [condition]
    with pytest.raises(ValidationError):
        Policy.model_validate(raw)
