"""Cases that touch each other, without a network."""
import asyncio
from types import SimpleNamespace

import pytest

from app import db, store
from app.engine.run import Run
from app.engine.theft import Theft
from app.llm.client import LLM
from app.llm.understand import read_with_words
from app.rules.change import build_change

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


def test_a_temporary_freeze_is_not_shown_as_held_after_the_run():
    store.new_run("R-end")
    case = theft(Run(store.current_run("R-end"), SimpleNamespace()), "K-1", "NB-1")
    case.state["freezes"] = [{"id": "F1", "account": "NB-1", "bank": "NEON", "amount": 5, "kind": "TEMPORARY", "status": "ACTIVE"},
                             {"id": "F2", "account": "NB-1", "bank": "NEON", "amount": 5, "kind": "PERMANENT", "status": "ACTIVE"}]
    case.run_ended()
    assert [f["status"] for f in case.freezes()] == ["LAPSED", "ACTIVE"]


def test_a_misread_message_from_a_frozen_account_becomes_a_release_request():
    store.new_run("R-nipa")
    run = Run(store.current_run("R-nipa"), LLM([]))

    async def account(_):
        return {"freezes": [{"status": "ACTIVE"}]}

    async def live(_self):
        return None
    run.city = SimpleNamespace(account=account)
    message = {"id": "M", "at": "", "bank": "DOEL", "text": "wallet theke taka tulte parchi na",
               "customer": {"id": "C", "name": "N", "accounts": ["DW-1"]}}

    async def misread(*_):
        return read_with_words(message["text"]) | {"intent": "QUESTION", "refs": [], "accounts": [], "reader": "LLM", "word_lists": "RELEASE"}
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("app.engine.run.understand", misread)
        patch.setattr("app.engine.release.Release.live", live)
        asyncio.run(run._take_in(message))
    assert next(iter(run.cases.values())).KIND == "RELEASE"


def test_a_freeze_accepted_just_after_a_rule_change_is_confirmed_under_the_new_rule():
    store.new_run("R-late")
    run = Run(store.current_run("R-late"), SimpleNamespace())
    event = {"bank": "DOEL", "withdrawn": "DW-C11", "document": {"id": "DW-NEW", "title": "New rule"}}
    change = build_change(event, run.policies.banks["DOEL"]["lanes"], "Every request now needs a trace and a statement.")
    run.changes.append(change)
    run.policies.apply(change)
    case = theft(run, "K-1", "DW-1")
    case.state["places"] = {"DW-1": {"tries": 1}}
    case._freeze_answered({"account_id": "DW-1", "amount": 100, "basis": "DW-C11"}, {"status": "ACCEPTED", "freeze_id": "F1"}, "DOEL")
    assert (case.freezes()[0]["status"], case.freezes()[0]["new_basis"]) == ("UNDER_REVIEW", "DW-NEW")


def test_a_case_of_an_ended_run_no_longer_looks_urgent():
    store.new_run("R-over")
    run = Run(store.current_run("R-over"), SimpleNamespace())
    live, old = theft(run, "K-1", "NB-1"), theft(run, "K-2", "NB-1")
    del run.cases[old.id]                                     # left open by an earlier version
    run._end()
    store.stop_open_cases()
    for case in (live, old):
        saved = store.get_case(case.id)
        assert (saved["status"], saved["urgent"]) == ("STOPPED", False)
