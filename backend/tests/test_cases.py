"""Cases that touch each other, without a network."""
import asyncio
from types import SimpleNamespace

import pytest

from app import db, store
from app.engine.run import Run
from app.engine.theft import Theft
from app.llm.client import LLM
from app.llm.understand import read_with_words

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
