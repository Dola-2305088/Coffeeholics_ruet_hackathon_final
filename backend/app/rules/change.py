"""Read a rule change that arrives during a run.

The new rule starts as a copy of the withdrawn one, and only what the document mentions is changed.
The LLM reads it too. Where the two readings differ we keep the stricter one: extra evidence is
accepted by a bank, missing evidence is not.
"""
import copy
import re

_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_EVIDENCE = {
    "TRACE": r"\btrace\b|ট্রেস",
    "ACCOUNT_CHECK": r"account check|অ্যাকাউন্ট চেক|হিসাব যাচাই",
    "STATEMENT": r"statement|বক্তব্য",
    "POLICE_REPORT": r"police report|\bGD\b|জিডি|পুলিশ রিপোর্ট",
    "APPROVAL": r"approval|অনুমোদন",
}
_NOT_NEEDED = r"no longer need|not need|not required|without|লাগবে না|ছাড়াই"
_LIMIT = r"(?:up to(?: and including)?|at most|no more than|maximum(?: of)?|সর্বোচ্চ)\D{0,12}([\d,]+)\s*(?:Tk|Taka|টাকা)"
_ABOVE = r"(?:above|over|more than)\D{0,6}([\d,]+)\s*(?:Tk|Taka)|([\d,]+)\s*(?:Tk|টাকার|Taka)\S*\s*(?:এর )?(?:বেশি|উপরে)"
_MINUTES = r"(\d+)\s*(?:minutes|মিনিট)"


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"[।\n]|(?<=[a-z\d*)])\.\s", text) if s.strip()]


def _number(text: str) -> int:
    return int(text.replace(",", ""))


def read_with_patterns(text: str) -> dict:
    """Facts the document states about freezes: evidence, limits and time windows."""
    found: dict = {"needs": []}
    for sentence in _sentences(text.translate(_DIGITS)):
        named = [k for k, pattern in _EVIDENCE.items() if re.search(pattern, sentence, re.I)]
        above = re.search(_ABOVE, sentence, re.I)
        if re.search(_NOT_NEEDED, sentence, re.I):
            found.setdefault("dropped", []).extend(named)
        elif above and {"POLICE_REPORT", "APPROVAL"} & set(named):
            amount = _number(above.group(1) or above.group(2))
            for kind, name in (("POLICE_REPORT", "police_above"), ("APPROVAL", "approval_above")):
                if kind in named:
                    found[name] = amount
        else:
            found["needs"] += named
        if limit := re.search(_LIMIT, sentence, re.I):
            found["per_request"] = _number(limit.group(1))
        if minutes := re.search(_MINUTES, sentence, re.I):
            found["minutes"] = int(minutes.group(1))
    found["needs"] = sorted(set(found["needs"]))
    return found


def build_change(event: dict, old_lanes: list[dict], text: str, llm: dict | None = None) -> dict:
    """Turn a RULE_CHANGE event into lanes that Policies.apply understands.

    A withdrawn document that allowed no freeze gives no lanes, so it can never open a new way to freeze.
    """
    facts, document = read_with_patterns(text), event["document"]
    llm = llm or {}
    needs = set(facts["needs"]) | {n for n in llm.get("needs", []) if n in _EVIDENCE}
    notes = []
    if llm and set(llm.get("needs", [])) != set(facts["needs"]):
        notes.append("The two readings of the document differ on evidence, so the stricter one is used")
    base = [lane for lane in old_lanes if lane["basis"] == event["withdrawn"]]
    if not base:
        notes.append(f"{event['withdrawn']} is not a rule about freezing, so the freeze rules stay as they are")
    lanes = []
    for old in base:
        lane = copy.deepcopy(old)
        lane["basis"] = document["id"]
        unconditional = {n for n in needs if not (n == "POLICE_REPORT" and "police_above" in facts)
                         and not (n == "APPROVAL" and "approval_above" in facts)}
        if unconditional:
            lane["needs"] = sorted(unconditional)
            if lane.get("confirm"):
                lane["confirm"]["needs"] = sorted(set(lane["confirm"]["needs"]) | (unconditional - {"POLICE_REPORT"}))
        lane["needs"] = [n for n in lane["needs"] if n not in facts.get("dropped", [])] or ["TRACE"]
        for name in ("police_above", "approval_above"):
            if name in facts:
                (lane["confirm"] if lane.get("confirm") and name == "police_above" else lane)[name] = facts[name]
        if "per_request" in facts:
            lane["per_request"] = facts["per_request"]
        if "minutes" in facts and lane["kind"] == "TEMPORARY":
            lane["minutes"] = facts["minutes"]
            lane.pop("seen_minutes", None)
        lane["source"] = f"{document['id']}: {document['title']}"
        lanes.append(lane)
    return {"bank": event["bank"], "withdrawn": event["withdrawn"], "document": document["id"],
            "lanes": lanes, "notes": notes}
