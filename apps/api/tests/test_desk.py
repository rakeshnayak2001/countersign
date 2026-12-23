"""Pausing for a person, resuming after a restart, and surviving crashes."""

import subprocess
import sys
from datetime import timedelta

import pytest
from langgraph.checkpoint.postgres import PostgresSaver
from sqlalchemy import select

from countersign.agents.graph import Team
from countersign.agents.investigator import Turn
from countersign.config import settings
from countersign.db import SessionLocal
from countersign.desk import Desk, NotReady
from countersign.llm import FakeModel
from countersign.models import Approval, Case, OutboxEmail, Payment, Spend, Vendor
from countersign.schemas import ActionAdapter
from countersign.service import ActionBlocked
from countersign.synth.render import render
from countersign.synth.world import NOW, make_world
from tests.test_graph import Script, answer, look, pick, rows
from tests.test_graph import desk as desk  # noqa: PLC0414

LARGE = pick("clean_large")


def pending(desk):
    return desk.session.scalars(select(Approval).where(Approval.status == "pending")).one()


def status(desk, case):
    desk.session.expire_all()
    return desk.session.get(Case, case.id).status


def test_approve_then_the_graph_pays(desk):
    desk(LARGE)
    assert status(desk, LARGE) == "needs_you"
    case_id = desk.desk.approve(pending(desk).id, "asha")
    assert desk.desk.resume(case_id)["outcome"] == "paid"
    assert (len(rows(desk, Payment)), status(desk, LARGE)) == (1, "done")


def test_edit_and_approve_pays_the_edited_amount(desk):
    desk(LARGE)
    approval = pending(desk)
    action = ActionAdapter.validate_python(approval.action)
    smaller = action.model_copy(update={"amount": action.amount - 5000})
    desk.desk.resume(desk.desk.approve(approval.id, "asha", edited=smaller))
    assert rows(desk, Payment)[0].amount == smaller.amount


def test_reject_ends_the_case(desk):
    desk(LARGE)
    desk.desk.reject(pending(desk).id, "asha", "Not ours")
    assert (rows(desk, Payment), status(desk, LARGE)) == ([], "rejected")
    with pytest.raises(NotReady):
        desk.desk.run(LARGE.id)


def test_approved_email_is_written_to_the_outbox(desk):
    case = pick("price_mismatch")
    desk(case)
    assert desk.desk.resume(desk.desk.approve(pending(desk).id, "asha"))["outcome"] == "emailed"
    assert (len(rows(desk, OutboxEmail)), status(desk, case)) == (1, "with_vendor")


def test_a_question_is_answered_and_the_approval_stays_open(desk):
    script = Script(LARGE)
    desk(LARGE, script)
    approval = pending(desk)
    script.turns = [look("vendor_history"), answer("explained", "vendor:1", summary="Known.")]
    case_id = desk.desk.ask(approval.id, "asha", "Have we paid them before?")
    desk.desk.answer(case_id, "Have we paid them before?")
    assert "Have we paid them before?" in next(r for r in script.asked if r.shape is Turn).text
    assert (status(desk, LARGE), pending(desk).id) == ("needs_you", approval.id)
    assert desk.session.get(Case, LARGE.id).summary["findings"][-1]["kind"] == "question 1"
    assert desk.desk.resume(desk.desk.approve(approval.id, "asha"))["outcome"] == "paid"


def test_questions_have_a_limit(desk):
    desk(LARGE)
    approval = pending(desk)
    for _ in range(5):
        desk.desk.answer(desk.desk.ask(approval.id, "asha", "Why?"), "Why?")
    with pytest.raises(ActionBlocked, match="limit of 5"):
        desk.desk.ask(approval.id, "asha", "Why?")


def test_new_risk_after_approval_asks_again(desk):
    desk(LARGE)
    case_id = desk.desk.approve(pending(desk).id, "asha")
    vendor = desk.session.scalar(select(Vendor).where(Vendor.tax_id == LARGE.invoice.vendor_tax_id))
    vendor.bank_changed_at = NOW
    desk.session.commit()
    assert desk.desk.resume(case_id)["outcome"] == "waiting"
    assert "recent_bank_change" in pending(desk).rules
    assert rows(desk, Payment) == []


def test_daily_budget_stops_new_work(desk):
    desk.session.add(Spend(day=NOW.date(), cost_usd=settings.daily_cost_usd))
    desk.session.flush()
    with pytest.raises(NotReady, match="budget"):
        desk(LARGE)


# --- real restarts: separate processes, real commits, the Postgres saver -----

RUN_AND_DIE = """
import os, sys
from tests.test_desk import real_desk
desk, saver = real_desk()
desk.run(int(sys.argv[1]))
os._exit(9)
"""


def real_desk(clock=lambda: NOW):
    context = PostgresSaver.from_conn_string(settings.database_url.replace("+psycopg", ""))
    saver = context.__enter__()
    saver.setup()
    team = Team(sessions=SessionLocal, model=FakeModel(Script(LARGE)), clock=clock)
    return Desk(team, saver), context


@pytest.fixture
def paused(committed, tmp_path):
    """A case that another process worked on until it paused, and then died."""
    with SessionLocal.begin() as session:
        make_world().load(session)
        document = render(LARGE, tmp_path).read_bytes()
        session.get_one(Case, LARGE.id).document = document
    died = subprocess.run([sys.executable, "-c", RUN_AND_DIE, str(LARGE.id)], capture_output=True)
    assert died.returncode == 9, died.stderr.decode()
    with SessionLocal() as session:
        approval = session.scalars(select(Approval)).one()
        assert session.get_one(Case, LARGE.id).status == "needs_you"
    desk, context = real_desk(lambda: NOW + timedelta(days=2))
    yield desk, approval.id
    context.__exit__(None, None, None)


def payments():
    with SessionLocal() as session:
        return len(session.scalars(select(Payment)).all())


def test_a_paused_case_survives_a_restart_two_days_later(paused):
    desk, approval_id = paused
    assert desk.resume(desk.approve(approval_id, "asha"))["outcome"] == "paid"
    assert payments() == 1


def test_a_crash_right_after_approval_is_recovered_once(paused):
    desk, approval_id = paused
    desk.approve(approval_id, "asha")  # and the server dies before resuming
    assert payments() == 0
    assert desk.recover() == [LARGE.id]
    assert desk.recover() == []
    assert payments() == 1


def test_a_crash_right_after_paying_does_not_pay_again(paused, monkeypatch):
    desk, approval_id = paused
    desk.approve(approval_id, "asha")
    from countersign import service

    with SessionLocal.begin() as session:  # paid, but the graph never heard about it
        approval = session.get_one(Approval, approval_id)
        action = ActionAdapter.validate_python(approval.action)
        service.execute(session, action, desk.team.clock(), approval_id)
        session.get_one(Case, LARGE.id).status = "working"
        approval.status = "approved"
    desk.recover()
    assert payments() == 1


def test_two_workers_cannot_take_the_same_case(paused):
    desk, _ = paused
    with desk._only_worker(LARGE.id), pytest.raises(NotReady, match="Someone else"):
        desk.run(LARGE.id)
