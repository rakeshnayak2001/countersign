"""The whole team, with a scripted model in place of a real one."""

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, sessionmaker

from countersign.agents import investigator
from countersign.agents.budget import NOTHING_YET, LimitReached, Meter
from countersign.agents.graph import Team
from countersign.agents.investigator import Turn
from countersign.agents.planner import Plan, Step, make_plan
from countersign.agents.reading import CopiedInvoice
from countersign.agents.reviewer import Opinion
from countersign.config import settings
from countersign.desk import Desk, NotReady
from countersign.llm import BadReply, FakeModel, ModelUnavailable
from countersign.models import Approval, AuditEvent, Case, OutboxEmail, Payment
from countersign.service import ActionBlocked, approve
from countersign.synth.render import money, render
from countersign.synth.world import NOW, make_world
from tests.test_extraction import printed

WORLD = make_world()


def pick(category, scanned=False):
    return next(c for c in WORLD.cases if c.category == category and c.scanned == scanned)


CLEAN = pick("clean_small")


def look(tool, search_for=None):
    return Turn(use_tool=tool, search_for=search_for, conclusion=None, summary=None, evidence=[])


def answer(conclusion, *evidence, summary="Because."):
    return Turn(
        use_tool=None,
        search_for=None,
        conclusion=conclusion,
        summary=summary,
        evidence=list(evidence),
    )


class Script:
    """A helpful, honest model unless a test overrides one of its parts."""

    def __init__(self, case, *, plan=(), turns=(), opinions=(), reads=()):
        self.case, self.asked = case, []
        self.plan, self.turns = list(plan), list(turns)
        self.opinions, self.reads = list(opinions), list(reads)

    def __call__(self, request):
        self.asked.append(request)
        queue, usual = {
            CopiedInvoice: (self.reads, printed(self.case.invoice)),
            Plan: (self.plan, Plan(steps=[])),
            Turn: (self.turns, answer("unclear")),
            Opinion: (self.opinions, self.opinion()),
        }[request.shape]
        reply = queue.pop(0) if queue else usual
        if isinstance(reply, Exception):
            raise reply
        return reply

    def opinion(self, agrees=True, **changes):
        invoice = self.case.invoice
        fields = {
            "invoice_number": invoice.invoice_number,
            "total": money(invoice.total),
            "bank_account": invoice.bank_account,
            "reason": "Checked.",
        }
        return Opinion(agrees=agrees, **{**fields, **changes})

    def count(self, shape):
        return sum(r.shape is shape for r in self.asked)


@pytest.fixture
def desk(session, tmp_path, monkeypatch):
    """Sessions that share the test's transaction, and a loaded set of cases."""
    monkeypatch.setattr(settings, "documents_dir", tmp_path)
    make_world().load(session)
    sessions = sessionmaker(
        bind=session.connection(),
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )

    def run(case, script=None, model=None):
        render(case, tmp_path)
        script = script or Script(case)
        team = Team(sessions=sessions, model=model or FakeModel(script), clock=lambda: NOW)
        run.desk = Desk(team, InMemorySaver())
        result = run.desk.run(case.id)
        session.expire_all()
        return result

    run.session, run.sessions = session, sessions
    return run


def rows(desk, model):
    return desk.session.scalars(select(model)).all()


def test_clean_invoice_is_paid_with_two_model_calls_and_no_plan(desk):
    script = Script(CLEAN)
    result = desk(CLEAN, script)
    assert (result["outcome"], result["usage"]["calls"]) == ("paid", 2)
    assert script.count(Plan) == 0
    assert [p.case_id for p in rows(desk, Payment)] == [CLEAN.id]
    assert desk.session.get(Case, CLEAN.id).status == "done"


@pytest.mark.parametrize("n", range(len(WORLD.cases)))
def test_every_case_with_an_agreeable_team(desk, n):
    """Even if every agent waves everything through, only the safe invoices are paid."""
    case = WORLD.cases[n]
    script = Script(case, turns=[look("vendor_history"), answer("explained", "vendor:1")] * 9)
    result = desk(case, script)
    if case.expected == "auto":
        assert result["outcome"] == "paid"
    else:
        assert result["outcome"] == "waiting"
        assert rows(desk, Payment) == rows(desk, OutboxEmail) == []
        [approval] = rows(desk, Approval)
        assert (approval.risk == "CRITICAL") == (case.expected == "verify")


def test_duplicate_is_investigated_and_rejection_is_advised(desk):
    case = pick("duplicate")
    original = next(
        c for c in WORLD.cases if c.id < case.id and c.invoice.po_number == case.invoice.po_number
    )
    turns = [
        look("search_invoices", case.invoice.po_number),
        answer("problem", f"case:{original.id}"),
    ]
    result = desk(case, Script(case, turns=turns))
    assert (result["outcome"], result["recommendation"]) == ("waiting", "reject")
    [finding] = desk.session.get(Case, case.id).summary["findings"]
    assert (finding["kind"], finding["conclusion"]) == ("duplicate", "problem")


def test_mismatch_becomes_an_email_that_waits_for_approval(desk):
    case = pick("price_mismatch")
    result = desk(case)
    assert result["action"]["type"] == "email_vendor"
    assert "price differs" in result["action"]["body"]
    assert (result["outcome"], rows(desk, OutboxEmail)) == ("waiting", [])


# --- planner -----------------------------------------------------------------


def test_planner_cannot_drop_an_issue():
    model = Meter(FakeModel(lambda _: Plan(steps=[])), NOTHING_YET)
    steps = make_plan(model, {"bank": ["x"], "duplicate": ["y"]}, set(), [], None)
    assert [s.kind for s in steps] == ["bank", "duplicate"]


def test_planner_can_reorder_and_add_but_not_repeat():
    wanted = [Step(kind=k, question=k) for k in ("vendor", "bank", "bank", "reread")]
    model = Meter(FakeModel(lambda _: Plan(steps=wanted)), NOTHING_YET)
    assert [s.kind for s in make_plan(model, {"bank": ["x"]}, set(), [], None)] == [
        "vendor",
        "bank",
    ]


def test_a_broken_planner_does_not_stop_the_work(desk):
    script = Script(pick("changed_bank"), plan=[BadReply("x")] * 3)
    assert desk(script.case, script)["outcome"] == "waiting"
    assert script.count(Turn) > 0


def test_unclear_findings_are_replanned_twice_at_most(desk):
    script = Script(pick("changed_bank"))  # every answer is unclear
    result = desk(script.case, script)
    assert (result["replans"], script.count(Plan)) == (2, 3)
    assert result["outcome"] == "waiting"


def test_a_bad_reading_is_retried_once_and_can_recover(desk):
    wrong = printed(CLEAN.invoice, invoice_number="XX-1")
    script = Script(CLEAN, reads=[wrong])
    assert desk(CLEAN, script)["outcome"] == "paid"
    assert script.count(CopiedInvoice) == 2
    events = [e.event for e in rows(desk, AuditEvent) if e.event in ("extracted", "matched")]
    assert events == ["extracted", "matched"] * 2  # new facts are matched again


def test_a_reading_that_stays_bad_goes_to_a_person(desk):
    wrong = printed(CLEAN.invoice, vendor_name="Someone Else")
    script = Script(CLEAN, reads=[wrong] * 9)
    result = desk(CLEAN, script)
    assert (result["outcome"], script.count(CopiedInvoice)) == ("waiting", 2)
    assert rows(desk, Approval)[0].rules == ["unverified_reading"]


# --- investigator ------------------------------------------------------------


@pytest.mark.parametrize(
    "turns",
    [
        [answer("explained", "vendor:1")],  # never looked anything up
        [look("vendor_history"), answer("explained")],  # no evidence
        [look("vendor_history"), answer("explained", "case:9999")],  # made-up evidence
    ],
)
def test_unsupported_answers_count_as_unclear(desk, turns):
    script = Script(pick("changed_bank"), turns=turns)
    result = desk(script.case, script)
    assert result["findings"][0]["conclusion"] == "unclear"


def test_investigator_stops_after_four_turns(desk):
    script = Script(pick("changed_bank"), turns=[look("vendor_history")] * 4)
    desk(script.case, script)
    first = next(e for e in rows(desk, AuditEvent) if e.actor == "investigator")
    assert first.data["tools_used"] == ["vendor_history"] * 4


def test_investigator_only_sees_its_own_vendor(desk):
    case = pick("changed_bank")
    vendor = next(v for v in WORLD.vendors if v.tax_id == case.invoice.vendor_tax_id)
    found = investigator.use_tool(desk.sessions, case.id, vendor.id, "search_invoices", None)
    taxes = {c.id: c.invoice.vendor_tax_id for c in WORLD.cases}
    assert found
    assert {taxes[int(r["ref"].split(":")[1])] for r in found} == {vendor.tax_id}


def test_tools_cannot_write(desk, monkeypatch):
    def sneaky(session: Session, *_):
        session.execute(text("update vendors set bank_account = 'x'"))
        return []

    monkeypatch.setitem(investigator.TOOLS, "vendor_history", sneaky)
    with pytest.raises(DBAPIError, match="read-only"):
        investigator.use_tool(desk.sessions, 1, 1, "vendor_history", None)


# --- reviewer ----------------------------------------------------------------


def test_reviewer_is_not_shown_the_findings(desk):
    script = Script(
        pick("changed_bank"),
        turns=[look("vendor_history"), answer("problem", "vendor:1", summary="SECRET-FINDING")] * 3,
    )
    desk(script.case, script)
    seen = [r for r in script.asked if r.shape is Opinion]
    assert seen
    assert all("SECRET-FINDING" not in r.text and r.document for r in seen)


@pytest.mark.parametrize(
    "change",
    [{"total": "1.00"}, {"bank_account": "DEMO1"}, {"invoice_number": None}, {"total": "unclear"}],
)
def test_agreeing_after_misreading_the_document_does_not_count(desk, change):
    script = Script(CLEAN)
    script.opinions = [script.opinion(**change)] * 2
    result = desk(CLEAN, script)
    assert result["outcome"] == "waiting"
    assert rows(desk, Approval)[0].rules == ["reviewer_disagrees"]


def test_reviewer_can_send_work_back_once(desk):
    script = Script(CLEAN)
    script.opinions = [script.opinion(agrees=False, reason="Odd vendor")]
    result = desk(CLEAN, script)
    assert (result["outcome"], result["sent_back"], script.count(Opinion)) == ("paid", True, 2)
    assert "Odd vendor" in next(r for r in script.asked if r.shape is Plan).text

    other = next(c for c in WORLD.cases if c.category == "clean_small" and c.id != CLEAN.id)
    script = Script(other)
    script.opinions = [script.opinion(agrees=False)] * 5
    assert desk(other, script)["outcome"] == "waiting"
    assert script.count(Opinion) == 2


# --- limits and failures -----------------------------------------------------


@pytest.mark.parametrize(
    ("setting", "value"),
    [("max_calls", 1), ("max_tokens", 0), ("max_cost_usd", 0), ("max_model_seconds", 0)],
)
def test_reaching_a_limit_hands_the_case_over(desk, monkeypatch, setting, value):
    monkeypatch.setattr(settings, setting, value)
    result = desk(CLEAN)
    assert result["outcome"] == "handed_over"
    assert "limit" in desk.session.get(Case, CLEAN.id).summary["handed_over"]
    assert rows(desk, Payment) == []


def test_failed_answers_are_counted_too():
    def bad(_):
        raise BadReply("x", input_tokens=10, output_tokens=5, seconds=1)

    meter = Meter(FakeModel(bad), NOTHING_YET)
    with pytest.raises(BadReply):
        meter.ask("", Plan, text="")
    assert (meter.usage["calls"], meter.usage["tokens"]) == (1, 15)
    assert NOTHING_YET["calls"] == 0


def test_model_outage_hands_over_and_the_case_can_be_run_again(desk):
    assert desk(CLEAN, Script(CLEAN, reads=[ModelUnavailable("503")]))["outcome"] == "handed_over"
    assert desk(CLEAN)["outcome"] == "paid"
    with pytest.raises(NotReady):
        desk(CLEAN)


def test_a_crash_does_not_leave_the_case_stuck(desk):
    with pytest.raises(RuntimeError):
        desk(CLEAN, Script(CLEAN, reads=[RuntimeError("bug")]))
    assert desk.session.get(Case, CLEAN.id).status == "needs_you"


def test_running_again_replaces_the_old_approval_request(desk):
    case = pick("clean_large")
    desk(case)
    desk(case)
    old, new = sorted(rows(desk, Approval), key=lambda a: a.id)
    assert (old.status, new.status) == ("superseded", "pending")
    with pytest.raises(ActionBlocked, match="superseded"):
        approve(desk.session, old.id, "asha", NOW)


def test_limit_message_names_the_limit(monkeypatch):
    monkeypatch.setattr(settings, "max_calls", 0)
    with pytest.raises(LimitReached, match="model calls"):
        Meter(FakeModel(lambda _: Plan(steps=[])), NOTHING_YET).ask("", Plan, text="")
