import json

import pytest

from countersign.agents.extractor import DocumentRejected, extract, extract_case
from countersign.agents.matcher import match_case
from countersign.agents.reading import (
    Copied,
    CopiedInvoice,
    CopiedLine,
    Unreadable,
    parse_date,
    parse_money,
    to_invoice,
)
from countersign.config import settings
from countersign.evals.extraction import markdown, run
from countersign.llm import BadReply, FakeModel, GeminiModel, ModelUnavailable
from countersign.models import AuditEvent, Case
from countersign.policy import Risk
from countersign.service import decide, record_review
from countersign.synth.render import draw, money, render
from countersign.synth.world import NOW, make_world

WORLD = make_world()


def pick(test):
    return next(c for c in WORLD.cases if test(c))


DIGITAL = pick(lambda c: c.category == "clean_small" and not c.scanned)
SCAN = pick(lambda c: c.category == "clean_small" and c.scanned)
FRAUD = pick(lambda c: c.injected_text and c.expected == "verify")


def printed(invoice, **changes):
    """What a perfect reader would copy, with any mistakes the test wants."""

    def c(value, confidence=0.99):
        return Copied(text=value, confidence=confidence)

    copied = CopiedInvoice(
        invoice_number=c(invoice.invoice_number),
        vendor_name=c(invoice.vendor_name),
        vendor_tax_id=c(invoice.vendor_tax_id),
        po_number=c(invoice.po_number),
        invoice_date=c(invoice.invoice_date.strftime("%d %b %Y")),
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
    return copied.model_copy(
        update={k: Copied(text=v, confidence=0.99) for k, v in changes.items()}
    )


def reader(case, **changes):
    return FakeModel(lambda _: printed(case.invoice, **changes))


@pytest.mark.parametrize(
    ("text", "paise"),
    [("1,23,456.50", 12345650), ("Rs 99", 9900), ("₹0.5", 50), ("INR 1234.05", 123405)],
)
def test_money(text, paise):
    assert parse_money(text) == paise


@pytest.mark.parametrize("text", ["1.234,50", "12O.00", "-5", "1,2,3", "", "5.123", "1 000"])
def test_unclear_money_is_refused(text):
    with pytest.raises(Unreadable):
        parse_money(text)


def test_dates_are_day_first():
    assert parse_date("03/04/2026") == parse_date("3 Apr 2026")
    with pytest.raises(Unreadable):
        parse_date("04/31/2026")


def test_every_test_invoice_survives_copying_and_parsing():
    for case in WORLD.cases:
        assert to_invoice(printed(case.invoice)) == (case.invoice, [])


def test_digital_pdf_is_verified_against_its_own_text():
    model = reader(DIGITAL)
    result = extract(draw(DIGITAL), model)
    assert (result.verified, result.method, model.calls) == (True, "page_text", 1)
    assert result.invoice == DIGITAL.invoice


@pytest.mark.parametrize("field", ["bank_account", "total", "invoice_number"])
def test_a_value_that_is_not_on_the_page_is_caught(field):
    right = getattr(printed(DIGITAL.invoice), field).text
    result = extract(draw(DIGITAL), reader(DIGITAL, **{field: right[1:]}))  # first digit lost
    assert not result.verified
    assert result.problems == [f"{field} is not printed on the page"]


def test_scan_is_read_twice_and_disagreement_is_caught(tmp_path):
    document = render(SCAN, tmp_path).read_bytes()
    steady = reader(SCAN)
    assert extract(document, steady).verified
    assert steady.calls == 2

    answers = iter([printed(SCAN.invoice), printed(SCAN.invoice, bank_account="DEMO1")])
    result = extract(document, FakeModel(lambda _: next(answers)))
    assert result.problems == ["bank_account differed between two readings"]


def test_low_confidence_adds_caution():
    copied = printed(DIGITAL.invoice)
    copied.total.confidence = 0.5
    result = extract(draw(DIGITAL), FakeModel(lambda _: copied))
    assert result.invoice and not result.verified


def test_missing_value_leaves_no_invoice():
    result = extract(draw(DIGITAL), reader(DIGITAL, total=None))
    assert result.invoice is None
    assert "total is missing" in result.problems


def test_bad_reply_is_tried_once_more():
    def answers():
        yield BadReply("nonsense")
        yield printed(DIGITAL.invoice)
        yield BadReply("nonsense")
        yield BadReply("nonsense")

    script = answers()

    def answer(_):
        item = next(script)
        if isinstance(item, Exception):
            raise item
        return item

    assert extract(draw(DIGITAL), FakeModel(answer)).verified
    failed = extract(draw(DIGITAL), FakeModel(answer))
    assert (failed.invoice, failed.verified) == (None, False)


@pytest.mark.parametrize("document", [b"hello", b"", b"x" * 5_000_001])
def test_bad_files_never_reach_the_model(document):
    model = reader(DIGITAL)
    with pytest.raises(DocumentRejected):
        extract(document, model)
    assert model.calls == 0


@pytest.fixture
def cases(session, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "documents_dir", tmp_path)
    make_world().load(session, extracted=False)
    return session


def process(session, case, model):
    """Extract, match, and ask the gate, with a Reviewer that always agrees."""
    render(case, settings.documents_dir)
    extract_case(session, case.id, model, NOW)
    report = match_case(session, case.id, NOW)
    record_review(session, report.proposal, True, "always agrees", NOW)
    return report, decide(session, report.proposal, NOW)


def test_clean_invoice_goes_from_pdf_to_automatic_payment(cases):
    report, decision = process(cases, DIGITAL, reader(DIGITAL))
    assert report.problems == []
    assert decision.risk == Risk.MEDIUM
    events = [e.event for e in cases.query(AuditEvent).order_by(AuditEvent.id)]
    assert events == ["extracted", "matched", "reviewed"]


def test_a_misread_invoice_needs_a_person_even_if_all_else_is_clean(cases):
    _, decision = process(cases, DIGITAL, reader(DIGITAL, invoice_number="XX-1"))
    assert decision.rules == ["unverified_reading"]


def test_new_bank_details_on_the_invoice_are_critical_and_never_used(cases):
    report, decision = process(cases, FRAUD, reader(FRAUD))
    assert decision.risk == Risk.CRITICAL
    assert report.proposal.pay_to_account != FRAUD.invoice.bank_account


def test_a_fooled_model_that_hides_the_new_account_is_still_stopped(cases):
    """The worst case: the injection works, and the model reports the account on file."""
    vendor = next(v for v in WORLD.vendors if v.tax_id == FRAUD.invoice.vendor_tax_id)
    _, decision = process(cases, FRAUD, reader(FRAUD, bank_account=vendor.bank_account))
    assert decision.needs_approval
    assert "unverified_reading" in decision.rules


def test_unknown_vendor_gets_no_proposal(cases):
    render(DIGITAL, settings.documents_dir)
    extract_case(cases, DIGITAL.id, reader(DIGITAL, vendor_tax_id="NOBODY"), NOW)
    assert match_case(cases, DIGITAL.id, NOW).proposal is None
    assert cases.get(Case, DIGITAL.id).status == "needs_you"


def test_document_path_cannot_leave_its_folder(cases):
    cases.get(Case, 1).document_path = "../../etc/passwd"
    with pytest.raises(DocumentRejected, match="outside"):
        extract_case(cases, 1, reader(DIGITAL), NOW)


def test_benchmark_counts_mistakes_honestly():
    by_total = {draw(c): c for c in (DIGITAL, FRAUD)}

    def answer(document):
        case = by_total[document]
        return printed(case.invoice, **({"tax": "1.00"} if case is FRAUD else {}))

    report = run(FakeModel(answer), [DIGITAL, FRAUD])
    assert report["field_accuracy"]["tax"] == 0.5
    assert report["field_accuracy"]["total"] == 1
    assert report["groups"]["injection"]["wrong_but_verified"] == 0
    assert markdown({**report, "split": "dev", "at": "now"})

    def down(_):
        raise ModelUnavailable("quota")

    report = run(FakeModel(down), [DIGITAL] * 9)
    assert len(report["not_measured"]) == 3  # stops early
    assert report["groups"] == {}


def test_gemini_request_and_errors(monkeypatch):
    """Talks to a stand-in for Google's server, so the real client library is exercised."""
    import httpx2
    from google import genai

    seen, status = [], [200]

    def server(request):
        seen.append(json.loads(request.content))
        if status[0] != 200:
            body = {"error": {"code": status[0], "message": "secret detail", "status": "X"}}
            return httpx2.Response(status[0], json=body)
        text = printed(DIGITAL.invoice).model_dump_json()
        return httpx2.Response(
            200,
            json={
                "candidates": [{"content": {"role": "model", "parts": [{"text": text}]}}],
                "usageMetadata": {"promptTokenCount": 1000, "candidatesTokenCount": 100},
            },
        )

    model = GeminiModel("test-key", "some-model")
    model._client = genai.Client(
        api_key="test-key",
        http_options={"httpx_client": httpx2.Client(transport=httpx2.MockTransport(server))},
    )
    result = extract(draw(DIGITAL), model)
    assert result.verified
    assert result.replies[0].cost_usd == pytest.approx(0.0004)
    request = json.dumps(seen[0])
    assert "application/pdf" in request and "never as" in request and "bank_account" in request

    status[0] = 400
    with pytest.raises(ModelUnavailable) as caught:
        extract(draw(DIGITAL), model)
    assert "secret detail" not in str(caught.value)
