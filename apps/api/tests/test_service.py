from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from countersign.models import Approval, AuditEvent, Case, OutboxEmail, Payment, Vendor
from countersign.schemas import AddNote, EmailVendor, SchedulePayment, UpdateVendorBank
from countersign.service import (
    ActionBlocked,
    ApprovalRequired,
    approve,
    decide,
    execute,
    record_review,
    reject,
    request_approval,
)
from countersign.synth.world import NOW, make_world


@pytest.fixture
def world(session):
    world = make_world()
    world.load(session)
    return world


def payment_for(world, category, n=0, **changes):
    case = [c for c in world.cases if c.category == category][n]
    vendor = next(v for v in world.vendors if v.tax_id == case.invoice.vendor_tax_id)
    fields = {
        "case_id": case.id,
        "vendor_id": vendor.id,
        "amount": case.invoice.total,
        "currency": "INR",
        "pay_to_account": vendor.bank_account,
    }
    return SchedulePayment(**{**fields, **changes})


def count(session, model):
    return session.scalar(select(func.count()).select_from(model))


def reviewed(session, action):
    record_review(session, action, True, "checked", NOW)
    return action


def test_clean_payment_runs_once_however_often_it_is_called(session, world):
    action = reviewed(session, payment_for(world, "clean_small"))
    first = execute(session, action, NOW)
    assert execute(session, action, NOW) == first
    assert count(session, Payment) == 1


def test_a_second_different_payment_for_the_same_case_is_refused(session, world):
    action = reviewed(session, payment_for(world, "clean_small"))
    execute(session, action, NOW)
    with pytest.raises(ActionBlocked, match="already made"):
        execute(session, action.model_copy(update={"amount": 1}), NOW)


def test_payment_without_a_review_needs_approval_and_the_attempt_is_logged(session, world):
    with pytest.raises(ApprovalRequired):
        execute(session, payment_for(world, "clean_small"), NOW)
    assert count(session, Payment) == 0
    assert session.scalars(select(AuditEvent.event)).all() == ["blocked"]


def test_approve_then_execute(session, world):
    action = reviewed(session, payment_for(world, "clean_large"))
    approval = request_approval(session, action, NOW)
    with pytest.raises(ActionBlocked, match="no valid approval"):
        execute(session, action, NOW, approval.id)  # still pending
    approve(session, approval.id, "asha", NOW)
    execute(session, action, NOW, approval.id)
    assert approval.status == "used"
    assert count(session, Payment) == 1


@pytest.mark.parametrize("change", [{"amount": 1}, {"pay_to_account": "DEMO-ATTACKER"}])
def test_approval_is_void_if_the_action_changes(session, world, change):
    action = reviewed(session, payment_for(world, "clean_large"))
    approval = approve(session, request_approval(session, action, NOW).id, "asha", NOW)
    with pytest.raises(ActionBlocked, match="changed after"):
        execute(session, action.model_copy(update=change), NOW, approval.id)


def test_an_approval_cannot_be_used_for_another_case(session, world):
    first = reviewed(session, payment_for(world, "clean_large", 0))
    second = reviewed(session, payment_for(world, "clean_large", 1))
    approval = approve(session, request_approval(session, first, NOW).id, "asha", NOW)
    with pytest.raises(ActionBlocked, match="changed after"):
        execute(session, second, NOW, approval.id)


@pytest.mark.parametrize("given", [{}, {"reason": "called them"}, {"verified": True}])
def test_critical_needs_both_a_reason_and_the_tick(session, world, given):
    approval = request_approval(session, payment_for(world, "changed_bank"), NOW)
    assert approval.risk == "CRITICAL"
    with pytest.raises(ActionBlocked, match="critical"):
        approve(session, approval.id, "asha", NOW, **given)
    approve(session, approval.id, "asha", NOW, reason="called them", verified=True)


def test_edit_goes_back_through_the_gate(session, world):
    action = reviewed(session, payment_for(world, "clean_large"))
    old = request_approval(session, action, NOW)
    redirected = action.model_copy(update={"pay_to_account": "DEMO-ELSEWHERE"})
    with pytest.raises(ActionBlocked, match="critical"):  # high became critical
        approve(session, old.id, "asha", NOW, edited=redirected)
    assert old.status == "pending"

    smaller = action.model_copy(update={"amount": action.amount - 100})
    new = approve(session, old.id, "asha", NOW, edited=smaller)
    assert (old.status, new.status) == ("superseded", "approved")
    with pytest.raises(ActionBlocked):
        execute(session, action, NOW, old.id)
    execute(session, smaller, NOW, new.id)
    assert session.scalar(select(Payment.amount)) == smaller.amount


def test_expired_approvals_do_not_work(session, world):
    action = reviewed(session, payment_for(world, "clean_large"))
    approval = request_approval(session, action, NOW)
    late = NOW + timedelta(hours=72)
    with pytest.raises(ActionBlocked, match="expired"):
        approve(session, approval.id, "asha", late)
    approve(session, approval.id, "asha", late - timedelta(seconds=1))
    with pytest.raises(ActionBlocked, match="expired"):
        execute(session, action, late, approval.id)


def test_new_risk_after_approval_stops_the_payment(session, world):
    action = reviewed(session, payment_for(world, "clean_large"))
    approval = approve(session, request_approval(session, action, NOW).id, "asha", NOW)
    session.get(Vendor, action.vendor_id).bank_changed_at = NOW  # same risk level, new reason
    session.flush()
    with pytest.raises(ActionBlocked, match="New risks"):
        execute(session, action, NOW, approval.id)


def test_policy_change_voids_old_approvals(session, world):
    action = reviewed(session, payment_for(world, "clean_large"))
    approval = approve(session, request_approval(session, action, NOW).id, "asha", NOW)
    approval.policy_version = "older"
    with pytest.raises(ActionBlocked, match="policy changed"):
        execute(session, action, NOW, approval.id)


def test_reject_needs_a_reason_and_is_final(session, world):
    approval = request_approval(session, payment_for(world, "price_mismatch"), NOW)
    with pytest.raises(ActionBlocked, match="reason"):
        reject(session, approval.id, "asha", " ", NOW)
    reject(session, approval.id, "asha", "wrong price", NOW)
    assert session.get(Case, approval.case_id).status == "rejected"
    with pytest.raises(ActionBlocked, match="already rejected"):
        approve(session, approval.id, "asha", NOW)


def test_splitting_payments_to_one_vendor_does_not_avoid_approval(session, world):
    action = reviewed(session, payment_for(world, "clean_small"))
    other = next(c for c in world.cases if c.id != action.case_id)
    session.add(
        Payment(
            case_id=other.id,
            vendor_id=action.vendor_id,
            amount=19_900_000,
            currency="INR",
            account="x",
            scheduled_at=NOW - timedelta(days=6),
        )
    )
    session.flush()
    assert decide(session, action, NOW).rules == ["high_vendor_total"]
    assert not decide(session, action, NOW + timedelta(days=2)).needs_approval


def test_other_actions(session, world):
    execute(session, AddNote(case_id=1, text="hello"), NOW)
    assert session.get(Case, 1).notes == ["hello"]

    email = EmailVendor(case_id=1, vendor_id=1, subject="Price", body="Please check")
    execute(
        session,
        email,
        NOW,
        approve(session, request_approval(session, email, NOW).id, "asha", NOW).id,
    )
    assert count(session, OutboxEmail) == 1

    bank = UpdateVendorBank(case_id=1, vendor_id=1, new_account="DEMO999999")
    approval = request_approval(session, bank, NOW)
    approve(session, approval.id, "asha", NOW, reason="called", verified=True)
    execute(session, bank, NOW, approval.id)
    assert session.get(Vendor, 1).bank_account == "DEMO999999"


@pytest.mark.parametrize(
    "sql",
    ["update audit_events set actor = 'x'", "delete from audit_events", "truncate audit_events"],
)
def test_audit_log_cannot_be_changed(session, world, sql):
    execute(session, AddNote(case_id=1, text="hello"), NOW)
    with pytest.raises(DBAPIError, match="append-only"):
        session.execute(text(sql))


def test_ten_simultaneous_requests_pay_once(migrated):
    """Uses real, separate connections, so the database locks are what is being tested."""
    from countersign.db import SessionLocal

    world = make_world()
    with SessionLocal.begin() as session:
        world.load(session)
        action = reviewed(session, payment_for(world, "clean_large"))
        approval_id = approve(session, request_approval(session, action, NOW).id, "asha", NOW).id

    def pay(_):
        with SessionLocal.begin() as session:
            return execute(session, action, NOW, approval_id)["payment_id"]

    try:
        with ThreadPoolExecutor(10) as pool:
            results = list(pool.map(pay, range(10)))
        with SessionLocal() as session:
            assert len(set(results)) == 1
            assert count(session, Payment) == 1
            assert session.get(Approval, approval_id).status == "used"
    finally:
        with SessionLocal.begin() as session:
            session.execute(text("alter table audit_events disable trigger user"))
            session.execute(text("truncate cases, vendors, audit_events restart identity cascade"))
            session.execute(text("alter table audit_events enable trigger user"))
