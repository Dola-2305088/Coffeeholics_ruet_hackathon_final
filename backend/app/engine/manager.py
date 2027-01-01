"""Takes events from the city, stores them, and hands them to their run."""
import asyncio

from sqlalchemy import select

from .. import db, store
from ..llm.client import LLM
from .run import Run


class Manager:
    def __init__(self):
        self.llm = LLM()
        self.runs: dict[str, Run] = {}
        self._tasks: set[asyncio.Task] = set()

    def receive(self, event: dict) -> None:
        """Store first, answer 200, work later. An event we can't store must not be answered with 200."""
        if event["kind"] == "CONNECTION_CHECK":
            return
        row = store.current_run(event["run_id"])
        stored = store.get_event(row["uid"], event["n"]) if row else None
        if row is None or (stored and not _same(stored["payload"], store.mask(event))):
            uid = store.new_run(event["run_id"])              # a restarted Test Runner counts from R-1 again
            row = store.current_run(event["run_id"])
            self.runs[uid] = Run(row, self.llm)
        store.add_event(row["uid"], event)
        run = self.runs.get(row["uid"])
        if run:
            self._spawn(run.work_through_events())

    def _spawn(self, work) -> None:
        task = asyncio.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def resume(self) -> None:
        """Called once at start: pick up every run that had not ended."""
        for row in store.rows(select(db.runs).where(db.runs.c.status != "ENDED")):
            run = self.runs[row["uid"]] = Run(row, self.llm)
            self._spawn(self._resume(run))

    @staticmethod
    async def _resume(run: Run) -> None:
        for wait in (1, 3, 9, 27):
            try:
                await run.resume()
                return
            except Exception as problem:
                store.add_failure("restart", repr(problem), run.uid)
                if getattr(problem, "code", "") in ("RUN_NOT_FOUND", "WRONG_KEY"):
                    store.save_run(run.uid, status="ENDED")   # a run of another city; its records stay
                    return
                await asyncio.sleep(wait)


def _same(a: dict, b: dict) -> bool:
    return a.get("kind") == b.get("kind") and a.get("token") == b.get("token") and a.get("id") == b.get("id") \
        and a.get("action_id") == b.get("action_id")
