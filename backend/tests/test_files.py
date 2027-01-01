import asyncio
from types import SimpleNamespace

from app.engine import case as case_module
from app.engine.case import Case


class Kind(Case):
    def step(self, *_, **__):
        pass


def test_a_scan_that_could_not_be_read_is_read_again(monkeypatch):
    readings = iter([{"reader": "OCR, weak"}, {"reader": "OCR"}])
    empty = {"kind": "OTHER", "transactions": [], "amounts": [], "time": None, "accounts": []}

    async def read(*_):
        return empty | next(readings)

    async def file(_url):
        return b""
    monkeypatch.setattr(case_module, "read_file", read)
    run = SimpleNamespace(uid="R", city=SimpleNamespace(file=file), llm=None, now=lambda: "", minutes_since=lambda _: 2)
    case = Kind(run, {"id": "R/1", "run_uid": "R", "city_case_id": None, "status": "OPEN", "bank": "BCB", "state": {"message": {}}})
    asyncio.run(case.read_attachment({"id": "F-1", "name": "gd.pdf", "url": "/f"}, "POLICE_REPORT"))
    assert case.state["files"][0]["again"]
    asyncio.run(case._read_again())
    assert len(case.state["files"]) == 1 and case.state["files"][0]["reader"] == "OCR" and not case.state["files"][0]["again"]
