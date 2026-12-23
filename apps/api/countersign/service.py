"""The only code that writes. Every action, whoever proposed it, goes through `execute`."""

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from countersign.config import settings
from countersign.facts import build_facts
from countersign.models import (
    Approval,
    AuditEvent,
    Case,
    Execution,
    OutboxEmail,
    Payment,
    Review,
    Vendor,
)
from countersign.policy import Decision, Risk, evaluate, load_policy
from countersign.schemas import (
    Action,
    ActionAdapter,
    AddNote,
    EmailVendor,
    SchedulePayment,
    TagCase,
    UpdateVendorBank,
    action_hash,
)


class ActionBlocked(Exception):
    """The action did not run. The message says why, in words a person can act on."""


class AlreadyPaid(ActionBlocked):
    pass


class ApprovalRequired(ActionBlocked):
    def __init__(self, decision: Decision) -> None:
        super().__init__("; ".join(decision.reasons))
        self.decision = decision


def audit(
    session: Session, now: datetime, actor: str, event: str, case_id: int | None, **data: Any
) -> None:
    session.add(AuditEvent(at=now, actor=actor, event=event, case_id=case_id, data=data))


def decide(session: Session, action: Action, now: datetime) -> Decision:
    return evaluate(action, build_facts(session, action, now), load_policy())


def record_review(
    session: Session, action: Action, agrees: bool, reason: str, now: datetime
) -> None:
    digest = action_hash(action)
    session.add(Review(case_id=action.case_id, action_hash=digest, agrees=agrees, reason=reason))
    audit(
        session,
        now,
        "reviewer",
        "reviewed",
        action.case_id,
        action_hash=digest,
        agrees=agrees,
        reason=reason,
    )
    session.flush()


# --- approvals ---------------------------------------------------------------


def request_approval(session: Session, action: Action, now: datetime) -> Approval:
    decision = decide(session, action, now)
    if not decision.needs_approval:
        raise ValueError("this action does not need approval")
    for old in session.scalars(
        select(Approval).where(
            Approval.case_id == action.case_id, Approval.status.in_(["pending", "approved"])
        )
    ):
        old.status = "superseded"  # one open question per case, so nobody signs a stale one
    approval = _new_approval(session, action, decision, now)
    _case(session, action.case_id).status = "needs_you"
    audit(
        session,
        now,
        "policy",
        "approval_requested",
        action.case_id,
        approval_id=approval.id,
        risk=decision.risk.name,
        rules=decision.rules,
        policy_version=decision.policy_version,
        action=approval.action,
    )
    session.flush()
    return approval


def approve(
    session: Session,
    approval_id: int,
    user: str,
    now: datetime,
    *,
    reason: str = "",
    verified: bool = False,
    edited: Action | None = None,
) -> Approval:
    """Approve as proposed, or edit and approve. An edit goes back through the gate."""
    approval = _open_approval(session, approval_id, now)
    if edited is not None:
        if edited.case_id != approval.case_id or edited.type != approval.action["type"]:
            raise ActionBlocked("An edit cannot change the case or the kind of action.")
        decision = decide(session, edited, now)
        _require_care(max(decision.risk, Risk.HIGH), reason, verified)
        approval.status = "superseded"
        approval = _new_approval(session, edited, decision, now)
    else:
        _require_care(Risk[approval.risk], reason, verified)
    approval.status = "approved"
    approval.decided_by, approval.decided_at = user, now
    approval.reason, approval.verified = reason or None, verified
    audit(
        session,
        now,
        user,
        "edited_and_approved" if edited else "approved",
        approval.case_id,
        approval_id=approval.id,
        action_hash=approval.action_hash,
        action=approval.action,
        reason=reason,
        verified=verified,
    )
    session.flush()
    return approval


def reject(session: Session, approval_id: int, user: str, reason: str, now: datetime) -> Approval:
    if not reason.strip():
        raise ActionBlocked("Give a reason for rejecting.")
    approval = _open_approval(session, approval_id, now)
    approval.status, approval.reason = "rejected", reason
    approval.decided_by, approval.decided_at = user, now
    _case(session, approval.case_id).status = "rejected"
    audit(session, now, user, "rejected", approval.case_id, approval_id=approval.id, reason=reason)
    session.flush()
    return approval


def _require_care(risk: Risk, reason: str, verified: bool) -> None:
    if risk >= Risk.CRITICAL and not (reason.strip() and verified):
        raise ActionBlocked("This is critical: type a reason and confirm you verified the details.")


def _new_approval(session: Session, action: Action, decision: Decision, now: datetime) -> Approval:
    approval = Approval(
        case_id=action.case_id,
        action=action.model_dump(mode="json"),
        action_hash=action_hash(action),
        risk=decision.risk.name,
        rules=decision.rules,
        policy_version=decision.policy_version,
        status="pending",
        created_at=now,
        expires_at=now + timedelta(hours=settings.approval_ttl_hours),
    )
    session.add(approval)
    session.flush()
    return approval


def _open_approval(session: Session, approval_id: int, now: datetime) -> Approval:
    approval = session.get(Approval, approval_id, with_for_update=True, populate_existing=True)
    if approval is None:
        raise ActionBlocked("Approval not found.")
    if approval.status != "pending":
        raise ActionBlocked(f"This approval is already {approval.status}.")
    if now >= approval.expires_at:
        raise ActionBlocked("This approval request has expired.")
    return approval


# --- execution ---------------------------------------------------------------


def idempotency_key(action: Action) -> str:
    if isinstance(action, SchedulePayment):
        return f"pay:{action.case_id}"  # one payment per case, even if the action was edited
    return f"{action.type}:{action.case_id}:{action_hash(action)}"


def execute(
    session: Session, action: Action, now: datetime, approval_id: int | None = None
) -> dict[str, Any]:
    """Run an action if policy allows it, and log the attempt if it does not.

    Every check happens before the first write, so when this raises ActionBlocked the only
    thing in the transaction is the audit event. Callers should commit it.
    """
    try:
        return _execute(session, action, now, approval_id)
    except ActionBlocked as blocked:
        audit(
            session,
            now,
            "policy",
            "blocked",
            action.case_id,
            action=action.model_dump(mode="json"),
            approval_id=approval_id,
            reason=str(blocked),
        )
        session.flush()
        raise


def _execute(
    session: Session, action: Action, now: datetime, approval_id: int | None
) -> dict[str, Any]:
    """Safe to call twice: the second call changes nothing.

    The case and vendor rows are locked first, so two requests for one case, or for one
    vendor, are handled one after the other and each sees the other's result.
    """
    case = session.get(Case, action.case_id, with_for_update=True, populate_existing=True)
    if case is None:
        raise ActionBlocked("Case not found.")
    if isinstance(action, SchedulePayment | UpdateVendorBank | EmailVendor):
        vendor = session.get(Vendor, action.vendor_id, with_for_update=True, populate_existing=True)
        if vendor is None:
            raise ActionBlocked("Vendor not found.")

    key, digest = idempotency_key(action), action_hash(action)
    done = session.scalar(select(Execution).where(Execution.idempotency_key == key))
    if done:
        if done.action_hash != digest:
            raise AlreadyPaid("A different payment was already made for this case.")
        return done.result

    # Decide again now, from current records. Things may have changed since the approval.
    decision = decide(session, action, now)
    if decision.needs_approval:
        approval = _usable_approval(session, digest, decision, approval_id, now)
        approval.status = "used"

    result = _perform(session, action, case, now)
    session.add(
        Execution(
            idempotency_key=key,
            case_id=case.id,
            action_hash=digest,
            approval_id=approval_id if decision.needs_approval else None,
            result=result,
            executed_at=now,
        )
    )
    audit(
        session,
        now,
        "executor",
        "executed",
        case.id,
        action=action.model_dump(mode="json"),
        risk=decision.risk.name,
        rules=decision.rules,
        policy_version=decision.policy_version,
        approval_id=approval_id,
        result=result,
    )
    session.flush()
    return result


def _usable_approval(
    session: Session, digest: str, decision: Decision, approval_id: int | None, now: datetime
) -> Approval:
    if approval_id is None:
        raise ApprovalRequired(decision)
    approval = session.get(Approval, approval_id, with_for_update=True, populate_existing=True)
    if approval is None or approval.status != "approved":
        raise ActionBlocked("There is no valid approval for this action.")
    if approval.action_hash != digest:
        raise ActionBlocked("The action changed after it was approved.")
    if now >= approval.expires_at:
        raise ActionBlocked("The approval has expired.")
    if approval.policy_version != decision.policy_version:
        raise ActionBlocked("The policy changed after this was approved.")
    if set(decision.rules) - set(approval.rules) or decision.risk > Risk[approval.risk]:
        raise ActionBlocked("New risks appeared after this was approved. Please review it again.")
    return approval


def _perform(session: Session, action: Action, case: Case, now: datetime) -> dict[str, Any]:
    match action:
        case SchedulePayment():
            payment = Payment(
                case_id=case.id,
                vendor_id=action.vendor_id,
                amount=action.amount,
                currency=action.currency,
                account=action.pay_to_account,
                scheduled_at=now,
            )
            session.add(payment)
            case.status = "done"
            session.flush()
            return {"payment_id": payment.id}
        case UpdateVendorBank():
            vendor = session.get_one(Vendor, action.vendor_id)
            vendor.bank_account, vendor.bank_changed_at = action.new_account, now
            return {"vendor_id": vendor.id}
        case EmailVendor():
            email = OutboxEmail(
                case_id=case.id,
                to=session.get_one(Vendor, action.vendor_id).email,
                subject=action.subject,
                body=action.body,
            )
            session.add(email)
            case.status = "with_vendor"
            session.flush()
            return {"email_id": email.id}
        case AddNote():
            case.notes = [*case.notes, action.text]
            return {"notes": len(case.notes)}
        case TagCase():
            case.tags = sorted({*case.tags, action.tag})
            return {"tags": case.tags}


def _case(session: Session, case_id: int) -> Case:
    case = session.get(Case, case_id)
    if case is None:
        raise ActionBlocked("Case not found.")
    return case


def approved_action(approval: Approval) -> Action:
    return ActionAdapter.validate_python(approval.action)
