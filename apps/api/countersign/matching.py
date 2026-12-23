"""Three-way match: invoice against purchase order against delivery receipt.

Plain arithmetic on purpose. A model never adds up money in this project.
"""

from collections import Counter
from collections.abc import Sequence
from typing import Any

from countersign.schemas import InvoiceData

TAX_RATE_PERCENT = 18


def tax_on(subtotal: int) -> int:
    return (subtotal * TAX_RATE_PERCENT + 50) // 100  # round half up, in paise


def arithmetic_problems(invoice: InvoiceData) -> list[str]:
    problems = []
    if sum(line.total for line in invoice.lines) != invoice.subtotal:
        problems.append("line items do not add up to the subtotal")
    if invoice.tax != tax_on(invoice.subtotal):
        problems.append("tax is not 18% of the subtotal")
    if invoice.subtotal + invoice.tax != invoice.total:
        problems.append("subtotal plus tax does not equal the total")
    return problems


def match_problems(
    invoice: InvoiceData,
    vendor_id: int,
    po_vendor_id: int,
    po_currency: str,
    po_lines: Sequence[dict[str, Any]],
    received_lines: Sequence[dict[str, Any]],
) -> list[str]:
    """Every reason the invoice does not match. An empty list is a clean match."""
    problems = arithmetic_problems(invoice)
    if po_vendor_id != vendor_id:
        problems.append("the purchase order belongs to a different vendor")
    if po_currency != invoice.currency:
        problems.append("currency differs from the purchase order")

    ordered = {line["sku"]: line for line in po_lines}
    received: Counter[str] = Counter()
    for line in received_lines:
        received[line["sku"]] += line["quantity"]
    billed: Counter[str] = Counter()
    for item in invoice.lines:
        billed[item.sku] += item.quantity  # a SKU split over two lines is still one quantity
        if item.sku not in ordered:
            problems.append(f"{item.sku} was never ordered")
        elif item.unit_price != ordered[item.sku]["unit_price"]:
            problems.append(f"{item.sku} price differs from the purchase order")
    for sku, quantity in billed.items():
        if sku in ordered and quantity > ordered[sku]["quantity"]:
            problems.append(f"{sku} billed more than ordered")
        if quantity > received[sku]:
            problems.append(f"{sku} billed more than received")
    return problems
