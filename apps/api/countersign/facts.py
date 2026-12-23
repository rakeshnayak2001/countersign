"""Looks up the facts the policy gate needs. Every answer comes from our own records."""

import re
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from countersign.matching import match_problems
from countersign.models import Case, Payment, PurchaseOrder, Receipt, Review, Vendor
from countersign.policy import Facts
from countersign.schemas import Action, InvoiceData, SchedulePayment, action_hash


def normalise(number: str) -> str:
    """'INV-0042', 'inv 0042' and 'INV/0042' are the same invoice number."""
    return re.sub(r"[^A-Z0-9]", "", number.upper())


def find_match_problems(session: Session, invoice: InvoiceData, vendor_id: int) -> list[str] | None:
    """Reasons the invoice does not match its order, or None if there is no order."""
    po = session.scalar(select(PurchaseOrder).where(PurchaseOrder.number == invoice.po_number))
    if po is None:
        return None
    receipts = session.scalars(select(Receipt).where(Receipt.po_id == po.id)).all()
    received = [line for receipt in receipts for line in receipt.lines]
    return match_problems(invoice, vendor_id, po.vendor_id, po.currency, po.lines, received)


def find_duplicates(session: Session, case: Case, invoice: InvoiceData) -> list[int]:
    """Cases that look like the same invoice: earlier ones, or any that were already paid."""
    paid = select(Payment.case_id)
    others = session.scalars(
        select(Case).where(
            Case.id != case.id,
            Case.invoice["vendor_tax_id"].astext == invoice.vendor_tax_id,
            (Case.id < case.id) | Case.id.in_(paid),
        )
    )
    found = []
    for other in others:
        theirs = InvoiceData.model_validate(other.invoice)
        same_number = normalise(theirs.invoice_number) == normalise(invoice.invoice_number)
        same_bill = (
            theirs.total == invoice.total
            and theirs.po_number == invoice.po_number
            and abs(theirs.invoice_date - invoice.invoice_date) <= timedelta(days=30)
        )
        if same_number or same_bill:
            found.append(other.id)
    return found


def build_facts(session: Session, action: Action, now: datetime) -> Facts:
    if not isinstance(action, SchedulePayment):
        return Facts()  # no other action has rules that depend on facts

    review = session.scalar(
        select(Review)
        .where(Review.case_id == action.case_id, Review.action_hash == action_hash(action))
        .order_by(Review.id.desc())
        .limit(1)
    )
    recent = session.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.vendor_id == action.vendor_id,
            Payment.scheduled_at > now - timedelta(days=7),
        )
    )
    known: dict[str, object] = {
        "amount": action.amount,
        "vendor_total_7d": int(recent or 0) + action.amount,
        "reviewer_agrees": review.agrees if review else None,
    }

    vendor = session.get(Vendor, action.vendor_id)
    if vendor:
        changed = vendor.bank_changed_at
        known |= {
            "vendor_age_days": (now - vendor.onboarded_at).days,
            "account_matches_master": action.pay_to_account == vendor.bank_account,
            "bank_ever_changed": changed is not None,
            "days_since_bank_change": (now - changed).days if changed else None,
        }

    case = session.get(Case, action.case_id)
    if case and case.invoice:
        invoice = InvoiceData.model_validate(case.invoice)
        problems = find_match_problems(session, invoice, action.vendor_id)
        known |= {
            "reading_verified": (case.extraction or {}).get("verified"),
            "amount_matches_invoice": (action.amount, action.currency)
            == (invoice.total, invoice.currency),
            "po_found": problems is not None,
            "match_clean": problems == [],
            "duplicate_suspected": bool(find_duplicates(session, case, invoice)),
        }
        if vendor:
            known |= {
                "vendor_matches_invoice": vendor.tax_id == invoice.vendor_tax_id,
                "invoice_account_matches_master": invoice.bank_account == vendor.bank_account,
            }
    return Facts.model_validate(known)
