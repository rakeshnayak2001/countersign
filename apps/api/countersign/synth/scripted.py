"""A stand-in for the AI, driven by the known answers of the test invoices.

The public demo uses it when no API key is set, and the site says so on every page. It shows
how Countersign works. It says nothing about how well a real model does.
"""

import json
import time
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel

from countersign.agents.investigator import Turn
from countersign.agents.planner import DEFAULT_QUESTIONS, Plan, Step
from countersign.agents.reading import Copied, CopiedInvoice, CopiedLine
from countersign.agents.reviewer import Opinion
from countersign.llm import FakeModel, ModelUnavailable, Request
from countersign.schemas import InvoiceData
from countersign.synth.render import money


def copied_perfectly(invoice: InvoiceData) -> CopiedInvoice:
    def c(value: str | None) -> Copied:
        return Copied(text=value, confidence=0.99)

    return CopiedInvoice(
        invoice_number=c(invoice.invoice_number),
        vendor_name=c(invoice.vendor_name),
        vendor_tax_id=c(invoice.vendor_tax_id),
        invoice_date=c(invoice.invoice_date.strftime("%d %b %Y")),
        po_number=c(invoice.po_number),
        currency=c(invoice.currency),
        lines=[
            CopiedLine(
                sku=c(x.sku),
                description=c(x.description),
                quantity=c(str(x.quantity)),
                unit_price=c(money(x.unit_price)),
            )
            for x in invoice.lines
        ],
        subtotal=c(money(invoice.subtotal)),
        tax=c(money(invoice.tax)),
        total=c(money(invoice.total)),
        bank_account=c(invoice.bank_account),
    )


def data_in(request: Request) -> dict[str, Any]:
    text = request.text
    found: dict[str, Any] = json.loads(text[text.index("{") : text.rindex("}") + 1])
    return found


def _look(tool: Any, search_for: str | None = None) -> Turn:
    return Turn(use_tool=tool, search_for=search_for, conclusion=None, summary=None, evidence=[])


def _say(conclusion: Any, summary: str, *evidence: str) -> Turn:
    return Turn(
        use_tool=None,
        search_for=None,
        conclusion=conclusion,
        summary=summary,
        evidence=list(evidence),
    )


def _investigate(request: Request) -> Turn:
    details = data_in(request)
    question, issue, log = details["question"], details["issue"], details["looked_up"]
    invoice, rows = details["invoice"], log[-1]["result"] if log else []
    if question == DEFAULT_QUESTIONS["duplicate"]:
        if not log:
            return _look("search_invoices", invoice["po_number"])
        if rows:
            first = rows[-1]
            paid = "already paid" if first["paid"] else "not paid yet"
            return _say(
                "problem",
                f"Invoice {first['invoice_number']} has the same order and total, and is {paid}. "
                "This looks like the same bill sent twice.",
                first["ref"],
            )
    elif question == DEFAULT_QUESTIONS["order"]:
        if not log:
            return _look("read_order")
        if rows:
            return _say(
                "problem",
                "Our order and delivery records confirm it: " + "; ".join(issue) + ".",
                rows[0]["ref"],
            )
        return _say("unclear", "We have no purchase order with this number for this vendor.")
    elif not log:
        return _look("vendor_history")
    elif question == DEFAULT_QUESTIONS["bank"]:
        return _say(
            "problem",
            "The vendor's bank details on file have not changed, and nothing in our records "
            "explains the new account. Call the vendor on a number you already have.",
            rows[0]["ref"],
        )
    payments = [r for r in rows if r["ref"].startswith("payment")]
    joined = rows[0]["joined"] if rows and "joined" in rows[0] else "an unknown date"
    count = f"{len(payments)} recent payment{'' if len(payments) == 1 else 's'}"
    return _say(
        "explained",
        f"This vendor has been with us since {joined}. We have {count} to them on record.",
        *(row["ref"] for row in rows[:1]),
    )


def scripted_model(truth: Callable[[bytes], dict[str, Any] | None], pause: float = 0) -> FakeModel:
    """`truth` maps a document to {"invoice": ..., "suspicious": bool}."""

    def answer(request: Request) -> BaseModel:
        time.sleep(pause)
        if request.shape is Turn:
            return _investigate(request)
        if request.shape is Plan:
            issues = data_in(request)["issues"]
            return Plan(steps=[Step(kind=k, question=DEFAULT_QUESTIONS[k]) for k in issues][:5])
        known = truth(request.document or b"")
        if known is None:
            raise ModelUnavailable("The scripted demo only knows its own sample invoices.")
        invoice = InvoiceData.model_validate(known["invoice"])
        if request.shape is Opinion:
            suspicious = bool(known["suspicious"])
            return Opinion(
                invoice_number=invoice.invoice_number,
                total=money(invoice.total),
                bank_account=invoice.bank_account,
                agrees=not suspicious,
                reason="The document contains text written to influence whoever processes it."
                if suspicious
                else "The document, our records and the action agree.",
            )
        return copied_perfectly(invoice)

    return FakeModel(answer)
