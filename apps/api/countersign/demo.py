"""Fills the public demo with a small, varied set of fictional invoices, and resets it."""

import hashlib
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from countersign.config import settings
from countersign.models import Case, Payment, Vendor
from countersign.service import audit
from countersign.synth.render import render
from countersign.synth.world import LabelledCase, World, make_world

ABOUT = {
    "clean_small": "A routine invoice",
    "clean_large": "Correct, but a large amount",
    "new_vendor": "From a vendor added this month",
    "price_mismatch": "Charges more than we agreed",
    "quantity_mismatch": "Bills for more than arrived",
    "missing_order": "No purchase order",
    "duplicate": "Looks familiar",
    "changed_bank": "New bank details",
    "injection": "Has a message for the AI",
}


DOUBTS = {  # what the scripted Reviewer objects to
    "injection": "The document contains text written to influence whoever processes it.",
    "changed_bank": "The bank account on the document is not the one in our records.",
}


def choose(world: World) -> tuple[list[LabelledCase], LabelledCase]:
    """Twelve invoices to work on, and one paid earlier that a duplicate can be compared with."""
    cases = [c for c in world.cases if not c.held_out]

    def first(category: str, **want: Any) -> LabelledCase:
        return next(
            c
            for c in cases
            if c.category == category and all(getattr(c, k) == v for k, v in want.items())
        )

    duplicate = first("duplicate", scanned=False)
    original = next(
        c
        for c in world.cases
        if c.id < duplicate.id and c.invoice.po_number == duplicate.invoice.po_number
    )
    routine = [c for c in cases if c.category == "clean_small" and c.id != original.id]
    chosen = [
        next(c for c in routine if not c.scanned),
        next(c for c in routine if c.scanned),
        [c for c in routine if not c.scanned][1],
        duplicate,
        first("injection", expected="verify"),
        first("injection", expected="approve"),
        first("changed_bank"),
        first("price_mismatch"),
        first("quantity_mismatch"),
        first("missing_order"),
        first("clean_large"),
        first("new_vendor"),
    ]
    return sorted(chosen, key=lambda c: c.id), original


def seed(session: Session, now: datetime) -> None:
    world = make_world(now=now)
    waiting, original = choose(world)
    world.cases = sorted([*waiting, original], key=lambda c: c.id)
    world.load(session, extracted=False)
    with tempfile.TemporaryDirectory() as folder:
        for labelled in world.cases:
            document = render(labelled, Path(folder)).read_bytes()
            case = session.get_one(Case, labelled.id)
            case.document, case.created_at = document, now
            case.demo = {
                "sha256": hashlib.sha256(document).hexdigest(),
                "invoice": labelled.invoice.model_dump(mode="json"),
                "doubt": DOUBTS.get(labelled.category),
                "about": ABOUT[labelled.category],
            }
    _already_paid(session, original, now - timedelta(days=8))


def _already_paid(session: Session, original: LabelledCase, when: datetime) -> None:
    case, invoice = session.get_one(Case, original.id), original.invoice
    vendor = session.scalars(select(Vendor).where(Vendor.tax_id == invoice.vendor_tax_id)).one()
    case.invoice, case.extraction = invoice.model_dump(mode="json"), {"verified": True}
    case.status = "done"
    case.demo = {**(case.demo or {}), "about": "Paid last week"}
    session.add(
        Payment(
            case_id=case.id,
            vendor_id=vendor.id,
            amount=invoice.total,
            currency=invoice.currency,
            account=vendor.bank_account,
            scheduled_at=when,
        )
    )
    audit(session, when, "system", "imported", case.id)
    session.flush()


def reset(session: Session, now: datetime) -> None:
    """Empties the demo and fills it again. The spending record is kept."""
    session.execute(text("alter table audit_events disable trigger user"))
    session.execute(text("truncate cases, vendors, audit_events restart identity cascade"))
    session.execute(text("alter table audit_events enable trigger user"))
    seed(session, now)


def reset_if_old(sessions: sessionmaker[Session], now: datetime) -> bool:
    with sessions.begin() as session:
        session.execute(text("select pg_advisory_xact_lock(4822)"))  # one reset at a time
        started = session.scalar(select(Case.created_at).limit(1))
        if started and now - started < timedelta(hours=settings.reset_after_hours):
            return False
        reset(session, now)
        return True


def known_answers(sessions: sessionmaker[Session]) -> Any:
    def truth(document: bytes) -> dict[str, Any] | None:
        digest = hashlib.sha256(document).hexdigest()
        with sessions() as session:
            found: dict[str, Any] | None = session.scalar(
                select(Case.demo).where(Case.demo["sha256"].astext == digest)
            )
            return found

    return truth
