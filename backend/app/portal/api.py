"""The portal API. Every route names who may call it."""
import time

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, insert, select, update

from .. import db, store
from ..rules.library import library
from ..rules.policy import BASE, bank_name
from . import auth, view

router = APIRouter(prefix="/api")


class SignIn(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


class SignUp(SignIn):
    name: str = Field(min_length=2, max_length=100)
    password: str = Field(min_length=8, max_length=200)
    bank: str


class Status(BaseModel):
    status: str


class NoticeText(BaseModel):
    text: str = Field(min_length=3, max_length=2000)


class Correction(BaseModel):
    account: str
    reason: str = Field(min_length=5, max_length=500)


# ---- sign-in ----

def _start_session(response: Response, user_id: int) -> None:
    response.set_cookie(auth.COOKIE, auth.make_cookie(user_id), httponly=True, samesite="lax", max_age=auth.HOURS * 3600)


@router.post("/signup")
def sign_up(body: SignUp, response: Response):
    if body.bank not in BASE:
        raise HTTPException(400, "Choose one of the five banks")
    email = body.email.strip().lower()
    if "@" not in email or store.one(select(db.users).where(db.users.c.email == email)):
        raise HTTPException(400, "This email can't be used")
    made = store.write(insert(db.users).values(email=email, name=body.name, password=auth.hash_password(body.password),
                                               role="OFFICER", bank=body.bank, status="PENDING", created=time.time()))
    store.write(update(db.banks).where(db.banks.c.id == body.bank, db.banks.c.status == "NONE").values(status="PENDING"))
    _start_session(response, made.inserted_primary_key[0])
    return {"ok": True}


@router.post("/signin")
def sign_in(body: SignIn, response: Response):
    user = store.one(select(db.users).where(db.users.c.email == body.email.strip().lower()))
    if not user or not auth.password_fits(body.password, user["password"]):
        raise HTTPException(401, "Wrong email or password")
    _start_session(response, user["id"])
    return {"ok": True}


@router.post("/signout")
def sign_out(response: Response):
    response.delete_cookie(auth.COOKIE)
    return {"ok": True}


@router.get("/me")
def me(user: dict = Depends(auth.current_user)):
    return {k: user.get(k) for k in ("email", "name", "role", "bank", "status", "bank_status")} | {"bank_name": bank_name(user["bank"] or "")}


# ---- shared helpers ----

def _costs(case_ids: list[str]) -> dict[str, float]:
    if not case_ids:
        return {}
    c = db.llm_calls.c
    return {r["case_id"]: r["cost"] for r in store.rows(
        select(c.case_id, func.sum(c.cost).label("cost")).where(c.case_id.in_(case_ids)).group_by(c.case_id))}


def _runs() -> list[dict]:
    c = db.runs.c
    return store.rows(select(c.uid, c.run_id, c.status, c.starts_at, c.ends_at, c.created, c.rules).order_by(c.created.desc()).limit(30))


def _cases(run: str | None) -> list[dict]:
    query = select(db.cases).order_by(db.cases.c.created.desc()).limit(300)
    return store.rows(query.where(db.cases.c.run_uid == run) if run else query)


def _steps(case_id: str) -> list[dict]:
    return store.rows(select(db.steps).where(db.steps.c.case_id == case_id).order_by(db.steps.c.id))


def _links(case: dict) -> list[dict]:
    """Cases tied to this one: same criminal account, or the same theft reported twice."""
    state, found = case["state"], []
    for other, accounts in state.get("linked", {}).items():
        found.append({"case": other, "why": "Stolen money of both victims reached " + ", ".join(accounts)})
    for other in state.get("reporters", []):
        found.append({"case": other, "why": "Another person reported the same theft"})
    for other in state.get("release_requests", []):
        found.append({"case": other, "why": "Someone asked to release money of this theft"})
    if state.get("money_of"):
        found.append({"case": state["money_of"], "why": "The frozen money was stolen from this case's victim"})
    if state.get("duplicate_of"):
        found.append({"case": state["duplicate_of"], "why": "This case covers the same theft"})
    for link in found:
        row = store.get_case(link["case"])
        link |= {"city_case_id": row and row["city_case_id"], "title": row and row["title"]}
    return found


def _full_case(case_id: str, bank: str | None) -> dict:
    case = store.get_case(case_id)
    if not case or (bank and not view.involves(case, bank)):
        raise HTTPException(404, "No such case")               # the same answer, so ids can't be probed
    steps, state = _steps(case_id), case["state"]
    calls = store.rows(select(db.llm_calls).where(db.llm_calls.c.case_id == case_id).order_by(db.llm_calls.c.id))
    home = bank in (None, case["bank"])
    answer = {
        "case": view.summary(case, sum(c["cost"] or 0 for c in calls), bank),
        "steps": view.steps_for(case, steps, bank) if bank else steps,
        "map": view.money_map(case, bank), "links": _links(case),
        "freezes": [f for f in state.get("freezes", []) if bank in (None, f["bank"])],
        "assessments": [a for a in state.get("assessments", {}).values() if bank is None or view.bank_of(a["account"]) == bank],
        "message": state["message"]["text"] if home else None,
        "to_caller": state.get("to_caller") or state.get("reply") if home else None, "to_bank": state.get("to_bank"),
        "llm_calls": [{k: c[k] for k in ("purpose", "model", "tokens_in", "tokens_out", "cost", "ok", "ms", "error")} for c in calls],
    }
    if state.get("verdict") and (bank is None or view.bank_of(state["verdict"]["account"]) == bank):
        answer["assessments"].append(state["verdict"])
    if bank:
        for key in ("links", "to_bank", "assessments"):
            answer[key] = view.hide_accounts(answer[key], bank)
        answer["sharing_note"] = None if len(case["banks"]) < 2 else (
            "This case crosses banks. You see everything about your own accounts and customer. For other banks you see the "
            "amounts and the path, with account numbers shortened, because their customers are not yours to see.")
    return answer


# ---- admin panel ----

@router.get("/admin/overview")
def overview(_: dict = Depends(auth.admin)):
    calls, cases = db.llm_calls.c, db.cases.c
    users = store.rows(select(db.users.c.id, db.users.c.email, db.users.c.name, db.users.c.bank, db.users.c.status).where(db.users.c.role == "OFFICER"))
    with db.engine.connect() as c:
        total = c.execute(select(func.coalesce(func.sum(calls.cost), 0), func.count(), func.coalesce(func.sum(calls.tokens_in + calls.tokens_out), 0))).one()
        handled = c.execute(select(func.count()).select_from(db.cases)).scalar()
        open_now = c.execute(select(func.count()).where(cases.status == "OPEN")).scalar()
    return {
        "banks": store.rows(select(db.banks).order_by(db.banks.c.id)), "users": users, "runs": _runs(),
        "totals": {"cost": total[0], "llm_calls": total[1], "tokens": total[2], "cases": handled, "open": open_now},
        "models": store.rows(select(calls.model, func.count().label("calls"), func.sum(calls.cost).label("cost"),
                                    func.avg(calls.ms).label("ms")).group_by(calls.model)),
        "failures": store.rows(select(db.failures).order_by(db.failures.c.id.desc()).limit(60)),
    }


@router.get("/admin/cases")
def all_cases(run: str | None = None, _: dict = Depends(auth.admin)):
    found = _cases(run)
    costs = _costs([c["id"] for c in found])
    return [view.summary(c, costs.get(c["id"], 0)) for c in found]


@router.get("/admin/case")
def any_case(id: str, _: dict = Depends(auth.admin)):
    return _full_case(id, None)


@router.post("/admin/banks/{bank}")
def set_bank(bank: str, body: Status, _: dict = Depends(auth.admin)):
    if body.status not in ("APPROVED", "SUSPENDED"):
        raise HTTPException(400, "APPROVED or SUSPENDED")
    store.write(update(db.banks).where(db.banks.c.id == bank).values(status=body.status))
    return {"ok": True}


@router.post("/admin/users/{user}")
def set_user(user: int, body: Status, _: dict = Depends(auth.admin)):
    """Approving a person from a new bank also approves the bank."""
    if body.status not in ("APPROVED", "REJECTED"):
        raise HTTPException(400, "APPROVED or REJECTED")
    row = store.one(select(db.users).where(db.users.c.id == user, db.users.c.role == "OFFICER"))
    if not row:
        raise HTTPException(404, "No such person")
    store.write(update(db.users).where(db.users.c.id == user).values(status=body.status))
    if body.status == "APPROVED":
        store.write(update(db.banks).where(db.banks.c.id == row["bank"], db.banks.c.status.in_(("NONE", "PENDING"))).values(status="APPROVED"))
    return {"ok": True}


# ---- bank portal ----

@router.get("/bank/runs")
def bank_runs(user: dict = Depends(auth.officer)):
    """Runs, with only this bank's rule changes."""
    return [r | {"rules": [c for c in r["rules"] or [] if c["bank"] == user["bank"]]} for r in _runs()]


@router.get("/bank/cases")
def bank_cases(run: str | None = None, user: dict = Depends(auth.officer)):
    found = [c for c in _cases(run) if view.involves(c, user["bank"])]
    costs = _costs([c["id"] for c in found])
    return [view.summary(c, costs.get(c["id"], 0), user["bank"]) for c in found]


@router.get("/bank/freezes")
def bank_freezes(run: str | None = None, user: dict = Depends(auth.officer)):
    found = []
    for case in _cases(run):
        found += [f | {"case": case["id"], "city_case_id": case["city_case_id"], "opened": case["opened"]}
                  for f in case["state"].get("freezes", []) if f["bank"] == user["bank"]]
    return found


@router.get("/bank/case")
def bank_case(id: str, user: dict = Depends(auth.officer)):
    return _full_case(id, user["bank"])


@router.get("/bank/notices")
def read_notices(user: dict = Depends(auth.officer)):
    return store.notices_of(user["bank"])


@router.post("/bank/notices")
def add_notice(body: NoticeText, user: dict = Depends(auth.officer)):
    store.write(insert(db.notices).values(bank=user["bank"], text=body.text, author=user["name"], updated=time.time()))
    return {"ok": True}


def _own_notice(notice: int, user: dict):
    return (db.notices.c.id == notice) & (db.notices.c.bank == user["bank"])


@router.put("/bank/notices/{notice}")
def replace_notice(notice: int, body: NoticeText, user: dict = Depends(auth.officer)):
    done = store.write(update(db.notices).where(_own_notice(notice, user)).values(text=body.text, author=user["name"], updated=time.time()))
    if not done.rowcount:
        raise HTTPException(404, "No such notice")
    return {"ok": True}


@router.delete("/bank/notices/{notice}")
def remove_notice(notice: int, user: dict = Depends(auth.officer)):
    store.write(delete(db.notices).where(_own_notice(notice, user)))
    return {"ok": True}


@router.get("/bank/documents")
def documents(user: dict = Depends(auth.officer)):
    """The bank's documents and the city's, to read only."""
    return [{k: d[k] for k in ("id", "issuer", "title", "effective", "replaces", "text")} for d in library.of_bank(user["bank"])]


@router.get("/bank/corrections")
def read_corrections(user: dict = Depends(auth.officer)):
    return store.corrections_of(user["bank"])


@router.post("/bank/case/correction")
def correct(id: str, body: Correction, user: dict = Depends(auth.officer)):
    """An officer says a decision about an account at their bank was wrong. Later similar cases use it."""
    case = store.get_case(id)
    if not case or not view.involves(case, user["bank"]):
        raise HTTPException(404, "No such case")
    state = case["state"]
    found = state.get("assessments", {}).get(body.account) or (state.get("verdict") if (state.get("verdict") or {}).get("account") == body.account else None)
    if not found or view.bank_of(body.account) != user["bank"]:
        raise HTTPException(400, "You can correct decisions about accounts at your own bank")
    if "release" in found:
        decision = "RELEASED" if found["release"] else "RELEASE_REFUSED"
    else:
        decision = "FROZEN" if found["freeze"] else "NOT_FROZEN"
    store.write(insert(db.corrections).values(
        case_id=id, bank=user["bank"], officer=user["name"], account=body.account, decision=decision, reason=store.mask(body.reason),
        features={"type": found["type"], "signs": [s["name"] for s in found["signs"] if s["name"] != "OFFICER_CORRECTION"]}, created=time.time()))
    store.add_step(id, case["run_uid"], "", "CORRECTION", f"{user['name']} marked the decision on {body.account} ({decision}) as wrong", {"reason": body.reason}, user["bank"])
    return {"ok": True}
