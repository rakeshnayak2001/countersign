from fastapi.testclient import TestClient


def test_health_and_policy(migrated):
    from countersign.main import app

    client = TestClient(app)
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/policy").json()["rules"]
