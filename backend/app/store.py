"""The system's own records. Everything the portal shows comes from here."""
import re
import time

from sqlalchemy import insert, select, update

from . import db

# Python's \d also matches Bangla digits; X covers numbers the city already shortened.
_PHONE = re.compile(r"(?<![\w-])(?:\+?(?:88|৮৮)[- ]?)?[0০][- ]?[1১I](?:[- ]?[\dX]){8,9}(?![\w])")


def mask(value):
    """Remove phone numbers from anything that is about to be stored or logged."""
    if isinstance(value, str):
        return _PHONE.sub("[phone hidden]", value)
    if isinstance(value, dict):
        return {k: ("[phone hidden]" if k == "phone" and v else mask(v)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [mask(v) for v in value]
    return value


def rows(query) -> list[dict]:
    with db.engine.connect() as c:
        return [dict(r._mapping) for r in c.execute(query)]


def one(query) -> dict | None:
    found = rows(query.limit(1))
    return found[0] if found else None


def write(statement):
    with db.engine.begin() as c:
        return c.execute(statement)


# ---- runs and events -------------------------------------------------------

def current_run(run_id: str) -> dict | None:
    return one(select(db.runs).where(db.runs.c.run_id == run_id).order_by(db.runs.c.created.desc()))


def new_run(run_id: str) -> str:
    """A restarted Test Runner counts from R-1 again, so our own id adds the time."""
    uid = f"{run_id}@{int(time.time() * 1000)}"
    write(insert(db.runs).values(uid=uid, run_id=run_id, status="JOINING", created=time.time(), rules=[]))
    return uid


def save_run(uid: str, **values) -> None:
    write(update(db.runs).where(db.runs.c.uid == uid).values(**values))


def get_event(uid: str, n: int) -> dict | None:
    return one(select(db.events).where(db.events.c.run_uid == uid, db.events.c.n == n))


def add_event(uid: str, event: dict) -> bool:
    """Returns False when this event is already stored: the city sends some twice."""
    if get_event(uid, event["n"]):
        return False
    write(insert(db.events).values(run_uid=uid, n=event["n"], kind=event["kind"],
                                   payload=mask(event), received=time.time(), done=False))
    return True


def event_done(uid: str, n: int) -> None:
    write(update(db.events).where(db.events.c.run_uid == uid, db.events.c.n == n).values(done=True))


def waiting_events(uid: str) -> list[dict]:
    return rows(select(db.events).where(db.events.c.run_uid == uid, db.events.c.done.is_(False))
                .order_by(db.events.c.n))


def messages_of(uid: str) -> list[dict]:
    return [r["payload"] for r in rows(select(db.events).where(db.events.c.run_uid == uid, db.events.c.kind == "MESSAGE"))]


def events_complete_until(uid: str) -> int:
    """The last event before the first gap, so that a hole in the middle is fetched too."""
    have, n = {r["n"] for r in rows(select(db.events.c.n).where(db.events.c.run_uid == uid))}, 0
    while n + 1 in have:
        n += 1
    return n


# ---- cases -----------------------------------------------------------------

def add_case(**values) -> None:
    write(insert(db.cases).values(created=time.time(), **mask(values)))


def save_case(case_id: str, **values) -> None:
    write(update(db.cases).where(db.cases.c.id == case_id).values(**mask(values)))


def stop_open_cases() -> None:
    """A case of a run that is over can't go on, so it must not look as if somebody still works on it."""
    over = select(db.runs.c.uid).where(db.runs.c.status == "ENDED")
    write(update(db.cases).where(db.cases.c.status == "OPEN", db.cases.c.run_uid.in_(over)).values(status="STOPPED", urgent=False))


def get_case(case_id: str) -> dict | None:
    return one(select(db.cases).where(db.cases.c.id == case_id))


def cases_of(uid: str) -> list[dict]:
    return rows(select(db.cases).where(db.cases.c.run_uid == uid).order_by(db.cases.c.created))


def add_step(case_id: str, uid: str, at: str, kind: str, title: str, detail=None,
             bank: str | None = None, failed: bool = False) -> None:
    write(insert(db.steps).values(case_id=case_id, run_uid=uid, at=at, real=time.time(), kind=kind,
                                  title=mask(title), detail=mask(detail or {}), bank=bank, failed=failed))


def add_llm_call(**values) -> None:
    write(insert(db.llm_calls).values(real=time.time(), **mask(values)))


def add_failure(source: str, message: str, uid: str | None = None, case_id: str | None = None) -> None:
    write(insert(db.failures).values(real=time.time(), run_uid=uid, case_id=case_id,
                                     source=source, message=mask(str(message))[:600]))


def notices_of(bank: str) -> list[dict]:
    return rows(select(db.notices).where(db.notices.c.bank == bank).order_by(db.notices.c.id))


def corrections_of(bank: str) -> list[dict]:
    return rows(select(db.corrections).where(db.corrections.c.bank == bank)
                .order_by(db.corrections.c.created.desc()).limit(50))
