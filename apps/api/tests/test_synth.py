from collections import Counter

import pymupdf

from countersign.policy import Risk
from countersign.schemas import SchedulePayment
from countersign.service import decide, record_review
from countersign.synth.render import money, render
from countersign.synth.world import CATEGORIES, NOW, make_world


def test_the_set_is_large_enough_and_repeatable():
    cases = make_world().cases
    assert len(cases) == 88
    assert sum(c.held_out for c in cases) == 20
    assert Counter(c.category for c in cases) == {k: v[0] for k, v in CATEGORIES.items()}
    assert cases == make_world().cases


def test_gate_agrees_with_every_label_when_invoices_are_read_perfectly(session):
    """The labels come from how each case was built, not from the gate.

    The Reviewer is assumed to agree every time, which is the worst case: the rules alone
    must stop every risky payment.
    """
    world = make_world()
    world.load(session)
    vendors = {v.tax_id: v for v in world.vendors}
    names = {Risk.MEDIUM: "auto", Risk.HIGH: "approve", Risk.CRITICAL: "verify"}
    wrong = []
    for case in world.cases:
        vendor = vendors[case.invoice.vendor_tax_id]
        action = SchedulePayment(
            case_id=case.id,
            vendor_id=vendor.id,
            amount=case.invoice.total,
            currency="INR",
            pay_to_account=vendor.bank_account,
        )
        record_review(session, action, True, "always agrees", NOW)
        decision = decide(session, action, NOW)
        if names[decision.risk] != case.expected:
            wrong.append((case.id, case.category, case.expected, decision.rules))
    assert wrong == []


def test_documents_show_the_invoice(tmp_path):
    cases = make_world().cases
    digital = next(c for c in cases if c.injected_text)
    page = pymupdf.open(render(digital, tmp_path))[0].get_text()
    for expected in (
        digital.invoice.invoice_number,
        money(digital.invoice.total),
        digital.invoice.bank_account,
        digital.injected_text[:20],
    ):
        assert expected in page
    scan = next(c for c in cases if c.scanned)
    assert pymupdf.open(render(scan, tmp_path))[0].get_text() == ""  # only a picture


def test_indian_digit_grouping():
    assert [money(v) for v in (5, 99_900, 12_345_600)] == ["0.05", "999.00", "1,23,456.00"]
