"""Takes events from the city, stores them, and hands them to their run."""
import asyncio

from sqlalchemy import select

from .. import db, store
from ..config import settings
from ..city.client import CityClient
from ..llm.client import LLM
from .run import Run


class Manager:
    def __init__(self):
        self.llm = LLM()
        self.runs: dict[str, Run] = {}
        self.city_link = "not checked yet"
        self._tasks: set[asyncio.Task] = set()

    def receive(self, event: dict) -> None:
        """Store first, answer 200, work later. An event we can't store must not be answered with 200."""
        if event["kind"] == "CONNECTION_CHECK":
            self._spawn(self.check_city())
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

    async def check_city(self) -> None:
        """Call the city once, so a wrong address or key shows at once in /health and on the Failures page."""
        city = CityClient()
        self.city_link = await city.check()
        await city.close()
        if self.city_link != "connected":
            store.add_failure("city", f"Can't reach {settings.city_url}: {self.city_link}")

    def _spawn(self, work) -> None:
        task = asyncio.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def resume(self) -> None:
        """Called once at start: pick up every run that had not ended."""
        store.stop_open_cases()
        self._spawn(self.check_city())
        for row in store.rows(select(db.runs).where(db.runs.c.status != "ENDED")):
            run = self.runs[row["uid"]] = Run(row, self.llm)
            self._spawn(self._resume(run))

    @staticmethod
    async def _resume(run: Run) -> None:
        for wait in (1, 3, 9) + (20,) * 40:                 # the city may be out of reach for a while
            try:
                await run.resume()
                return
            except Exception as problem:
                store.add_failure("restart", repr(problem), run.uid)
                if getattr(problem, "code", "") == "RUN_NOT_FOUND":
                    store.save_run(run.uid, status="ENDED")   # a run of another city; its records stay
                    store.stop_open_cases()
                    return
                await asyncio.sleep(wait)


def _same(a: dict, b: dict) -> bool:
    return a.get("kind") == b.get("kind") and a.get("token") == b.get("token") and a.get("id") == b.get("id") \
        and a.get("action_id") == b.get("action_id")
