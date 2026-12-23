"""Shapes the web app reads. Nothing here can change anything."""

from typing import Any

import pymupdf
from sqlalchemy import select
from sqlalchemy.orm import Session

from countersign.agents.extractor import load_document
from countersign.models import (
    Approval,
    AuditEvent,
    Case,
    OutboxEmail,
    Payment,
    PurchaseOrder,
    Receipt,
    Vendor,
)
from countersign.policy import load_policy


def open_approval(session: Session, case_id: int) -> Approval | None:
    return session.scalar(
        select(Approval).where(Approval.case_id == case_id, Approval.status == "pending")
    )


def case_row(session: Session, case: Case) -> dict[str, Any]:
    invoice, approval = case.invoice or {}, open_approval(session, case.id)
    summary = case.summary or {}
    return {
        "id": case.id,
        "status": case.status,
        "about": (case.demo or {}).get("about"),
        "vendor": invoice.get("vendor_name"),
        "number": invoice.get("invoice_number"),
        "total": invoice.get("total"),
        "risk": approval.risk if approval else None,
        "recommendation": summary.get("recommendation"),
        "handed_over": summary.get("handed_over"),
    }


def case_detail(session: Session, case: Case) -> dict[str, Any]:
    invoice = case.invoice or {}
    vendor = session.scalar(select(Vendor).where(Vendor.tax_id == invoice.get("vendor_tax_id")))
    po = session.scalar(
        select(PurchaseOrder).where(PurchaseOrder.number == invoice.get("po_number"))
    )
    received = session.scalars(select(Receipt).where(Receipt.po_id == po.id)).all() if po else []
    payment = session.scalar(select(Payment).where(Payment.case_id == case.id))
    email = session.scalar(select(OutboxEmail).where(OutboxEmail.case_id == case.id))
    approval = open_approval(session, case.id)
    why = {rule.id: rule.why for rule in load_policy().rules}
    extraction = case.extraction or {}
    return {
        **case_row(session, case),
        "invoice": case.invoice,
        "summary": case.summary,
        "reading": {k: extraction.get(k) for k in ("verified", "method", "problems")}
        if extraction
        else None,
        "places": places(case),
        "vendor_on_file": {
            "name": vendor.name,
            "bank_account": vendor.bank_account,
            "since": vendor.onboarded_at.date().isoformat(),
        }
        if vendor
        else None,
        "order": {"number": po.number, "lines": po.lines, "received": [r.lines for r in received]}
        if po
        else None,
        "approval": {
            "id": approval.id,
            "action": approval.action,
            "risk": approval.risk,
            "why": [why.get(rule, "No rule covers this.") for rule in approval.rules],
            "expires_at": approval.expires_at.isoformat(),
        }
        if approval
        else None,
        "payment": {"amount": payment.amount, "account": payment.account} if payment else None,
        "email": {"to": email.to, "subject": email.subject, "body": email.body} if email else None,
    }


def places(case: Case) -> dict[str, list[float]]:
    """Where each value is printed, as fractions of the page: x, y, width, height."""
    fields = (case.extraction or {}).get("fields", {})
    if not fields:
        return {}
    found: dict[str, list[float]] = {}
    with pymupdf.open(stream=load_document(case), filetype="pdf") as pdf:
        page = pdf[0]
        width, height = page.rect.width, page.rect.height
        for name, value in fields.items():
            hits = page.search_for(value["text"]) if value["text"] else []
            if hits:
                # Totals sit below line amounts, so the last match is the right one for them.
                box = hits[-1] if name in ("subtotal", "tax", "total") else hits[0]
                found[name] = [
                    round(box.x0 / width, 4),
                    round(box.y0 / height, 4),
                    round(box.width / width, 4),
                    round(box.height / height, 4),
                ]
    return found


def page_image(document: bytes) -> bytes:
    with pymupdf.open(stream=document, filetype="pdf") as pdf:
        return bytes(pdf[0].get_pixmap(dpi=144).tobytes("png"))


def events(session: Session, case_id: int, after: int = 0) -> list[dict[str, Any]]:
    found = session.scalars(
        select(AuditEvent)
        .where(AuditEvent.case_id == case_id, AuditEvent.id > after)
        .order_by(AuditEvent.id)
    )
    return [
        {"id": e.id, "at": e.at.isoformat(), "actor": e.actor, "event": e.event, "data": e.data}
        for e in found
    ]
