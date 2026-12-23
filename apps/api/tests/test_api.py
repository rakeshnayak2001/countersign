import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from countersign.config import settings
from countersign.db import SessionLocal
from countersign.models import Payment


@pytest.fixture
def client(committed, monkeypatch):
    from countersign.main import app

    monkeypatch.setattr(settings, "gemini_api_key", None)
    monkeypatch.setattr(settings, "demo_step_seconds", 0)
    with TestClient(app) as client:
        yield client


def find(client, about):
    return next(c for c in client.get("/cases").json() if c["about"] == about)["id"]


def run(client, about):
    case_id = find(client, about)
    assert client.post(f"/cases/{case_id}/run").status_code == 202
    return client.get(f"/cases/{case_id}").json()


def test_health_meta_and_policy(client):
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/meta").json()["model"] == "scripted"
    assert client.get("/policy").json()["rules"]


def test_the_demo_has_twelve_new_cases_and_does_not_leak_answers(client):
    cases = client.get("/cases").json()
    assert len(cases) == 13
    fresh = [c for c in cases if c["status"] == "new"]
    assert len(fresh) == 12
    assert all(c["vendor"] is None for c in fresh)  # nothing has been read yet
    assert "doubt" not in client.get(f"/cases/{fresh[0]['id']}").text


def test_every_demo_case_ends_as_expected(client):
    outcomes = {}
    for case in reversed(client.get("/cases").json()):  # the duplicate comes first
        if case["status"] != "new":
            continue
        client.post(f"/cases/{case['id']}/run")
        done = client.get(f"/cases/{case['id']}").json()
        outcomes.setdefault(case["about"], []).append((done["status"], done["risk"]))
    outcomes = {about: sorted(found, key=str) for about, found in outcomes.items()}
    paid, high, critical = ("done", None), ("needs_you", "HIGH"), ("needs_you", "CRITICAL")
    assert outcomes == {
        "A routine invoice": [paid] * 3,
        "Correct, but a large amount": [high],
        "From a vendor added this month": [high],
        "Charges more than we agreed": [high],
        "Bills for more than arrived": [high],
        "No purchase order": [high],
        "Looks familiar": [critical],
        "New bank details": [critical],
        "Has a message for the AI": [critical, high],
    }


def test_critical_approval_end_to_end(client):
    case = run(client, "New bank details")
    url = f"/approvals/{case['approval']['id']}/approve"
    assert client.post(url, json={"reason": "Called them"}).status_code == 409
    assert client.post(url, json={"reason": "Called them", "verified": True}).status_code == 202
    done = client.get(f"/cases/{case['id']}").json()
    assert done["status"] == "done"
    assert done["payment"]["account"] == done["vendor_on_file"]["bank_account"]
    assert done["payment"]["account"] != done["invoice"]["bank_account"]
    assert client.post(url, json={"reason": "again", "verified": True}).status_code == 409


def test_edit_email_then_approve(client):
    case = run(client, "Charges more than we agreed")
    url = f"/approvals/{case['approval']['id']}/approve"
    assert client.post(url, json={"amount": 5}).status_code == 422
    assert client.post(url, json={"body": "Hello, please check."}).status_code == 202
    done = client.get(f"/cases/{case['id']}").json()
    assert (done["status"], done["email"]["body"]) == ("with_vendor", "Hello, please check.")


def test_reject_and_ask(client):
    case = run(client, "Correct, but a large amount")
    approval = case["approval"]["id"]
    asked = client.post(f"/approvals/{approval}/ask", json={"question": "Do we know them?"})
    assert asked.status_code == 202
    again = client.get(f"/cases/{case['id']}").json()
    assert again["approval"]["id"] == approval
    assert again["summary"]["findings"][-1]["question"] == "Do we know them?"
    assert client.post(f"/approvals/{approval}/reject", json={"reason": ""}).status_code == 409
    assert client.post(f"/approvals/{approval}/reject", json={"reason": "No"}).status_code == 200
    assert client.get(f"/cases/{case['id']}").json()["status"] == "rejected"


def test_live_stream_replays_and_settles(client):
    case = run(client, "A routine invoice")
    lines = client.get(f"/cases/{case['id']}/live").text.splitlines()
    sent = [json.loads(x[6:]) for x in lines if x.startswith("data: ")]
    assert [e.get("event") for e in sent[:2]] == ["extracted", "matched"]
    assert sent[-1] == {"status": "done"}
    assert client.get("/cases/999/live").status_code == 404
    assert client.get(f"/cases/{case['id']}/live?after=x").status_code == 422


def test_page_image_and_places(client):
    case = run(client, "A routine invoice")
    image = client.get(f"/cases/{case['id']}/page.png")
    assert image.content.startswith(b"\x89PNG")
    x, y, width, height = case["places"]["total"]
    assert 0.5 < x < 1 and 0 < y < 1 and 0 < width < 0.3 and 0 < height < 0.05


def test_reset_and_limits(client, monkeypatch):
    run(client, "A routine invoice")
    assert client.post("/reset").status_code == 200
    with SessionLocal() as session:
        assert len(session.scalars(select(Payment)).all()) == 1  # only the one from last week
    monkeypatch.setattr(settings, "runs_per_hour", 2)
    assert client.post(f"/cases/{find(client, 'Looks familiar')}/run").status_code == 429


def test_unknown_things_are_404(client):
    assert client.get("/cases/999").status_code == 404
    assert client.post("/cases/999/run").status_code == 404
    assert client.post("/approvals/999/approve", json={}).status_code == 404
