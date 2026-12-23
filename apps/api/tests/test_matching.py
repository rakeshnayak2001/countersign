from countersign.matching import match_problems, tax_on
from countersign.schemas import InvoiceLine
from countersign.synth.world import make_world, reprice

WORLD = make_world()
CASE = next(c for c in WORLD.cases if c.category == "clean_small")
PO = next(p for p in WORLD.orders if p.number == CASE.invoice.po_number)
RECEIVED = next(r for r in WORLD.receipts if r.po_id == PO.id).lines


def problems(invoice=CASE.invoice, vendor=PO.vendor_id, currency="INR", received=RECEIVED):
    return match_problems(invoice, vendor, PO.vendor_id, currency, PO.lines, received)


def test_clean():
    assert problems() == []


def test_wrong_vendor_and_currency():
    assert len(problems(vendor=999, currency="USD")) == 2


def test_partial_delivery():
    short = [{**RECEIVED[0], "quantity": RECEIVED[0]["quantity"] - 1}, *RECEIVED[1:]]
    assert problems(received=short) == [f"{RECEIVED[0]['sku']} billed more than received"]


def test_item_nobody_ordered():
    extra = InvoiceLine(sku="GOLD", description="Gold bar", quantity=1, unit_price=100)
    found = problems(reprice(CASE.invoice, [*CASE.invoice.lines, extra]))
    assert "GOLD was never ordered" in found


def test_billing_the_same_item_twice_on_separate_lines():
    first = CASE.invoice.lines[0]
    found = problems(reprice(CASE.invoice, [*CASE.invoice.lines, first]))
    assert f"{first.sku} billed more than ordered" in found


def test_tax_rounds_half_up():
    assert [tax_on(v) for v in (100, 25, 3)] == [18, 5, 1]
