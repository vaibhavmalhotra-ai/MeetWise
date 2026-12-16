from fastapi.testclient import TestClient

from meetwise.api.main import app

client = TestClient(app)


def test_health():
    assert client.get("/health").json()["status"] == "ok"


def test_import_and_fetch():
    r = client.post("/meetings", json={"meeting_id": "api1", "transcript": "A: hi\nB: hello"})
    assert r.status_code == 201 and r.json()["turns"] == 2
    assert client.get("/meetings/api1").json()["turns"][1]["speaker"] == "B"


def test_import_rejects_malformed():
    r = client.post("/meetings", json={"meeting_id": "bad", "transcript": "no label"})
    assert r.status_code == 422
