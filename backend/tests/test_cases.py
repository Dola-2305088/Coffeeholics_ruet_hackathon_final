"""Cases that touch each other, without a network."""
from types import SimpleNamespace

from app import db, store
from app.engine.run import Run
from app.engine.theft import Theft

db.create_tables()


def theft(run, name, account):
    row = {"id": f"{run.uid}/{name}", "run_uid": run.uid, "city_case_id": name, "kind": "THEFT", "status": "OPEN", "bank": "BCB",
           "state": {"message": {"id": name, "at": "2027-01-01T23:00:00+06:00", "customer": {"id": name, "name": name, "accounts": []}},
                     "assessments": {account: {"account": account, "freeze": True, "score": 6, "ref": "TX-1"}}}}
    store.add_case(**row, outcome=None, title="", customer=name, banks=["BCB"], urgent=True, unsure=[], opened="", closed=None)
    case = run.cases[row["id"]] = Theft(run, row)
    return case


def test_victims_of_the_same_account_are_linked_both_ways():
    store.new_run("R-link")
    run = Run(store.current_run("R-link"), SimpleNamespace())
    first, second, other = theft(run, "K-1", "NB-1"), theft(run, "K-2", "NB-1"), theft(run, "K-3", "NB-9")
    second._link("NB-1")
    second._link("NB-1")
    assert first.state["linked"] == {second.id: ["NB-1"]} and second.state["linked"] == {first.id: ["NB-1"]}
    assert "linked" not in other.state
    assert store.get_case(first.id)["state"]["linked"]
