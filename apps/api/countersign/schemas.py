"""Shapes shared by every part of the system. Money is always an integer number of paise."""

import hashlib
import json
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class InvoiceLine(Strict):
    sku: str
    description: str
    quantity: int = Field(gt=0)
    unit_price: int = Field(ge=0)

    @property
    def total(self) -> int:
        return self.quantity * self.unit_price


class InvoiceData(Strict):
    """What an invoice says. Untrusted: it may be misread, or written by an attacker."""

    invoice_number: str
    vendor_name: str
    vendor_tax_id: str
    invoice_date: date
    po_number: str | None
    currency: str
    lines: list[InvoiceLine]
    subtotal: int
    tax: int
    total: int
    bank_account: str


class SchedulePayment(Strict):
    type: Literal["schedule_payment"] = "schedule_payment"
    case_id: int
    vendor_id: int
    amount: int = Field(gt=0)
    currency: str
    pay_to_account: str


class UpdateVendorBank(Strict):
    type: Literal["update_vendor_bank"] = "update_vendor_bank"
    case_id: int
    vendor_id: int
    new_account: str = Field(min_length=6)


class EmailVendor(Strict):
    type: Literal["email_vendor"] = "email_vendor"
    case_id: int
    vendor_id: int
    subject: str
    body: str


class AddNote(Strict):
    type: Literal["add_note"] = "add_note"
    case_id: int
    text: str


class TagCase(Strict):
    type: Literal["tag_case"] = "tag_case"
    case_id: int
    tag: str


Action = Annotated[
    SchedulePayment | UpdateVendorBank | EmailVendor | AddNote | TagCase,
    Field(discriminator="type"),
]
ActionAdapter: TypeAdapter[Action] = TypeAdapter(Action)


def action_hash(action: Action) -> str:
    """Fingerprint of the exact action. An approval is only valid for one fingerprint."""
    canonical = json.dumps(action.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()
