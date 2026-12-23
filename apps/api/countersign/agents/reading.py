"""Turns text copied from an invoice into typed values, and checks the copying.

The model only copies what is printed. Converting "1,23,456.00" to a number is our job,
because a model that does both can get either wrong without anyone noticing.
"""

import re
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from countersign.schemas import InvoiceData

DATE_FORMATS = ["%d %b %Y", "%d %B %Y", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y"]
MINIMUM_CONFIDENCE = 0.8


class Copied(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str | None = Field(description="Exactly as printed, or null if it is not there")
    confidence: float = Field(ge=0, le=1, description="How clearly it could be read")


class CopiedLine(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: Copied
    description: Copied
    quantity: Copied
    unit_price: Copied


class CopiedInvoice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    invoice_number: Copied
    vendor_name: Copied
    vendor_tax_id: Copied
    invoice_date: Copied
    po_number: Copied
    currency: Copied = Field(description="Three-letter code, such as INR")
    lines: list[CopiedLine]
    subtotal: Copied
    tax: Copied
    total: Copied
    bank_account: Copied

    def fields(self) -> dict[str, Copied]:
        """Every copied value, with a readable path such as 'lines.0.quantity'."""
        found = {
            name: value
            for name in type(self).model_fields
            if isinstance(value := getattr(self, name), Copied)
        }
        for i, line in enumerate(self.lines):
            found |= {f"lines.{i}.{name}": getattr(line, name) for name in CopiedLine.model_fields}
        return found


class Unreadable(ValueError):
    pass


def parse_money(text: str) -> int:
    """'Rs 1,23,456.50' becomes 12345650 paise. Anything ambiguous is refused, not guessed."""
    cleaned = re.sub(r"^(INR|Rs\.?|₹)\s*", "", text.strip(), flags=re.IGNORECASE)
    if not re.fullmatch(r"\d{1,3}(,\d{2,3})*(\.\d{1,2})?|\d+(\.\d{1,2})?", cleaned):
        raise Unreadable(f"{text!r} is not a clear amount")
    rupees, _, paise = cleaned.replace(",", "").partition(".")
    return int(rupees) * 100 + int(paise.ljust(2, "0") or 0)


def parse_date(text: str) -> date:
    for pattern in DATE_FORMATS:
        try:
            return datetime.strptime(text.strip(), pattern).date()  # noqa: DTZ007
        except ValueError:
            continue
    raise Unreadable(f"{text!r} is not a clear date")


def parse_quantity(text: str) -> int:
    if not re.fullmatch(r"[0-9]+", text.strip()):
        raise Unreadable(f"{text!r} is not a whole number")
    return int(text)


def to_invoice(copied: CopiedInvoice) -> tuple[InvoiceData | None, list[str]]:
    """The typed invoice, or None and everything that stopped us building it."""
    problems: list[str] = []

    def take[T](field: str, value: Copied, convert: type[str] | object = str) -> object:
        if value.text is None or not value.text.strip():
            problems.append(f"{field} is missing")
            return None
        try:
            return convert(value.text.strip())  # type: ignore[operator]
        except Unreadable as error:
            problems.append(f"{field}: {error}")
            return None

    po = (copied.po_number.text or "").strip()
    raw = {
        "invoice_number": take("invoice_number", copied.invoice_number),
        "vendor_name": take("vendor_name", copied.vendor_name),
        "vendor_tax_id": take("vendor_tax_id", copied.vendor_tax_id),
        "invoice_date": take("invoice_date", copied.invoice_date, parse_date),
        "po_number": po if re.search(r"\d", po) else None,  # "Not given" is not a number
        "currency": take("currency", copied.currency),
        "lines": [
            {
                "sku": take(f"line {i} sku", line.sku),
                "description": line.description.text or "",
                "quantity": take(f"line {i} quantity", line.quantity, parse_quantity),
                "unit_price": take(f"line {i} unit price", line.unit_price, parse_money),
            }
            for i, line in enumerate(copied.lines, start=1)
        ],
        "subtotal": take("subtotal", copied.subtotal, parse_money),
        "tax": take("tax", copied.tax, parse_money),
        "total": take("total", copied.total, parse_money),
        "bank_account": take("bank_account", copied.bank_account),
    }
    if not copied.lines:
        problems.append("no line items were found")
    if problems:
        return None, problems
    try:
        return InvoiceData.model_validate(raw), []
    except ValidationError as error:
        return None, [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors()]


def not_on_page(copied: CopiedInvoice, page_text: str) -> list[str]:
    """Copied values that are not printed on the page: a model mistake, or a model that was fooled.

    Whole words only. Otherwise '1,340.00' would be "found" inside '11,340.00'.
    """
    page = f" {' '.join(page_text.split())} "
    return [
        name
        for name, value in copied.fields().items()
        if name != "currency"  # printed inside "Total (INR)"
        and value.text
        and value.text.strip()
        and f" {' '.join(value.text.split())} " not in page
    ]


def differences(a: InvoiceData, b: InvoiceData) -> list[str]:
    """Fields that matter and differ between two readings. Wording of descriptions does not."""

    def facts(invoice: InvoiceData) -> dict[str, object]:
        values = invoice.model_dump(exclude={"lines", "vendor_name"})
        return values | {"lines": [(x.sku, x.quantity, x.unit_price) for x in invoice.lines]}

    first, second = facts(a), facts(b)
    return [name for name in first if first[name] != second[name]]


def unsure(copied: CopiedInvoice) -> list[str]:
    """A model's confidence is only a hint, so it may add caution and never remove it."""
    return [
        name
        for name, value in copied.fields().items()
        if value.text
        and value.confidence < MINIMUM_CONFIDENCE
        and not name.endswith(("description", "vendor_name"))
    ]
