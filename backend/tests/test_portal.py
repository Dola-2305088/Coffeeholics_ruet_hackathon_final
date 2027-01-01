import pytest
from fastapi.testclient import TestClient

from app import store
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        store.add_case(id="R/M1", run_uid="R", city_case_id="K-1", kind="THEFT", status="CLOSED", outcome="RECOVERED", title="t", customer="Victim Name",
                       bank="BCB", banks=["BCB", "NEON"], urgent=False, unsure=[], opened="2027-01-01T23:00:00+06:00", closed=None,
                       state={"message": {"text": "secret words"}, "trace": {"stolen": 5, "cashed": 0, "places": [{"account": "NB-4471", "received": 5, "left": 5, "honest": False}],
                              "moves": [{"ref": "TX-1", "at": "", "source": "BC-1029", "target": "NB-4471", "amount": 5}]}, "freezes": [],
                              "assessments": {"NB-4471": {"account": "NB-4471", "type": "SALARY", "freeze": True, "score": 5, "signs": [{"name": "A", "points": 5, "text": "x"}]}}})
        store.add_step("R/M1", "R", "", "ANSWER", "The caller said something private")
        yield c


def officer(client, bank):
    email = f"{bank.lower()}@example.com"
    client.post("/api/signup", json={"email": email, "password": "long-password", "name": "Officer", "bank": bank})
    client.post("/api/signin", json={"email": email, "password": "long-password"})


def as_admin(client):
    client.post("/api/signin", json={"email": "admin@goldenhour.example", "password": "test-password"})


def test_nothing_before_approval_and_nothing_while_suspended(client):
    officer(client, "NEON")
    assert client.get("/api/bank/cases").status_code == 403
    as_admin(client)
    user = next(u for u in client.get("/api/admin/overview").json()["users"] if u["bank"] == "NEON")
    client.post(f"/api/admin/users/{user['id']}", json={"status": "APPROVED"})
    officer(client, "NEON")
    assert len(client.get("/api/bank/cases", params={"run": "R"}).json()) == 1
    as_admin(client)
    client.post("/api/admin/banks/NEON", json={"status": "SUSPENDED"})
    officer(client, "NEON")
    assert client.get("/api/bank/cases").status_code == 403
    as_admin(client)
    client.post("/api/admin/banks/NEON", json={"status": "APPROVED"})


def test_the_other_bank_sees_the_path_but_not_the_victim(client):
    officer(client, "NEON")
    text = client.get("/api/bank/case", params={"id": "R/M1"}).text
    for private in ("Victim Name", "secret words", "BC-1029", "something private"):
        assert private not in text
    assert "NB-4471" in text


def test_a_bank_outside_the_case_gets_404_and_officers_are_not_admins(client):
    officer(client, "SKY")
    as_admin(client)
    user = next(u for u in client.get("/api/admin/overview").json()["users"] if u["bank"] == "SKY")
    client.post(f"/api/admin/users/{user['id']}", json={"status": "APPROVED"})
    officer(client, "SKY")
    assert client.get("/api/bank/case", params={"id": "R/M1"}).status_code == 404
    assert client.get("/api/admin/overview").status_code == 403


def test_notices_belong_to_one_bank(client):
    officer(client, "NEON")
    client.post("/api/bank/notices", json={"text": "On Thursday we close at 2 PM"})
    notice = client.get("/api/bank/notices").json()[0]["id"]
    officer(client, "SKY")
    assert client.get("/api/bank/notices").json() == []
    assert client.put(f"/api/bank/notices/{notice}", json={"text": "changed"}).status_code == 404


def test_events_need_the_key(client):
    event = {"run_id": "R-0", "n": 0, "kind": "CONNECTION_CHECK", "at": ""}
    assert client.post("/events", json=event).status_code == 401
    assert client.post("/events", json=event, headers={"Authorization": "Bearer test-key"}).status_code == 200


def test_an_uptime_monitor_can_use_head(client):
    assert client.head("/health").status_code == 200 and client.get("/health").json()["ok"]
