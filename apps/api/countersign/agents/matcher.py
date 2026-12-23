"""Matcher: finds the vendor and order, compares them with the invoice, proposes a payment.

There is no model here. Comparing numbers has one right answer, so plain code is cheaper,
faster and more reliable. Explaining a mismatch is the Investigator's job.
"""

from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from countersign.facts import find_duplicates, find_match_problems
from countersign.models import Case, Vendor
from countersign.schemas import InvoiceData, SchedulePayment
from countersign.service import audit


class MatchReport(BaseModel):
    vendor_id: int | None
    order_found: bool
    bank_matches: bool | None
    problems: list[str]
    possible_duplicates: list[int]
    proposal: SchedulePayment | None


def match_case(session: Session, case_id: int, now: datetime) -> MatchReport:
    case = session.get_one(Case, case_id)
    if case.invoice is None:
        raise ValueError("the invoice has not been read yet")
    invoice = InvoiceData.model_validate(case.invoice)
    vendor = session.scalar(select(Vendor).where(Vendor.tax_id == invoice.vendor_tax_id))
    if vendor is None:
        report = MatchReport(
            vendor_id=None,
            order_found=False,
            bank_matches=None,
            possible_duplicates=[],
            proposal=None,
            problems=["the vendor's tax ID is not in our records"],
        )
    else:
        found = find_match_problems(session, invoice, vendor.id)
        problems = ["there is no matching purchase order"] if found is None else found
        report = MatchReport(
            vendor_id=vendor.id,
            order_found=found is not None,
            bank_matches=invoice.bank_account == vendor.bank_account,
            problems=problems,
            possible_duplicates=find_duplicates(session, case, invoice),
            # The account always comes from our records, never from the invoice.
            proposal=SchedulePayment(
                case_id=case.id,
                vendor_id=vendor.id,
                amount=invoice.total,
                currency=invoice.currency,
                pay_to_account=vendor.bank_account,
            )
            if invoice.total > 0
            else None,
        )
    audit(session, now, "matcher", "matched", case.id, **report.model_dump(mode="json"))
    session.flush()
    return report
