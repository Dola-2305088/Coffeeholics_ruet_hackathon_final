"""What each bank may see of a case.

A case can cross banks. The rule: a bank sees every step about itself and the case's own story, but for
another bank it sees only that the money went there and how much. It never sees the other bank's
customers, account numbers in full, or evidence. Hiding happens here, on the server.
"""
import re

from ..rules.policy import bank_name, bank_of

_ACCOUNT = re.compile(r"\b(BC|DW|NB|OH|SK)-(\d+)\b")
SHARED_KINDS = {"CASE", "CLOSED", "UNSURE", "SYSTEM"}


def hide_accounts(value, bank: str):
    """BC-1029 becomes BC-**29 for every bank but its own."""
    if isinstance(value, str):
        return _ACCOUNT.sub(lambda m: m[0] if bank_of(m[0]) == bank else f"{m[1]}-**{m[2][-2:]}", value)
    if isinstance(value, dict):
        return {hide_accounts(k, bank): hide_accounts(v, bank) for k, v in value.items()}
    if isinstance(value, list):
        return [hide_accounts(v, bank) for v in value]
    return value


def involves(case: dict, bank: str) -> bool:
    return bank in (case["banks"] or [])


def steps_for(case: dict, steps: list[dict], bank: str) -> list[dict]:
    """The customer's own bank also sees the conversation with its customer."""
    home = case["bank"] == bank
    shown = []
    for step in steps:
        about = step["bank"]
        if about == bank or (about is None and (home or step["kind"] in SHARED_KINDS)):
            shown.append({**step, "title": hide_accounts(step["title"], bank), "detail": hide_accounts(step["detail"], bank)})
        elif about and step["kind"] in ("TRACE", "RESULT", "RULE"):
            shown.append({**step, "title": hide_accounts(step["title"], bank), "detail": {"hidden": f"Details belong to {bank_name(about)}"}})
    return shown


def money_map(case: dict, bank: str | None = None) -> dict:
    """Where the stolen money went, bank by bank, and what was frozen."""
    state = case["state"]
    trace, freezes = state.get("trace"), state.get("freezes", [])
    if not trace:
        return {"nodes": [], "moves": [], "stolen": 0, "frozen": 0, "cashed": 0}
    held: dict[str, int] = {}
    for freeze in freezes:
        if freeze["status"] in ("ACTIVE", "UNDER_REVIEW"):
            held[freeze["account"]] = held.get(freeze["account"], 0) + freeze["amount"]
    places = {p["account"]: p for p in trace["places"]}
    names = dict.fromkeys([m["source"] for m in trace["moves"]] + [m["target"] for m in trace["moves"]])
    nodes = [{"account": a, "bank": bank_of(a) or "CASH", "received": places.get(a, {}).get("received", 0),
              "left": places.get(a, {}).get("left", 0), "honest": places.get(a, {}).get("honest", False),
              "frozen": held.get(a, 0), "victim": a not in places and a != "CASH"} for a in names]
    answer = {"nodes": nodes, "moves": trace["moves"], "stolen": trace["stolen"], "cashed": trace["cashed"], "frozen": sum(held.values())}
    return hide_accounts(answer, bank) if bank else answer


def summary(case: dict, cost: float = 0, bank: str | None = None) -> dict:
    state = case["state"]
    freezes = state.get("freezes", [])                         # the total, as on the money map; no account is named
    keys = ("id", "run_uid", "city_case_id", "kind", "status", "outcome", "title", "bank", "banks", "urgent", "unsure", "opened", "closed")
    row = {k: case[k] for k in keys} | {
        "customer": case["customer"] if bank in (None, case["bank"]) else "Customer of " + bank_name(case["bank"]),
        "cost": cost, "frozen": sum(f["amount"] for f in freezes if f["status"] == "ACTIVE"),
        "stolen": (state.get("trace") or {}).get("stolen", 0)}
    if bank and bank != case["bank"] and case["kind"] != "THEFT":
        row["title"] = case["kind"].title()
    return hide_accounts(row, bank) if bank else row
