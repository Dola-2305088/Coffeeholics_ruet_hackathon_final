"""Decide how likely it is that an account is used by the crew.

Every sign adds or removes points and is written down in words, so an officer can check the sum.
No single sign is enough to freeze: the strongest gives 3 and the bar is 4 (City Notice 3).
"""
from .profile import SMALL, Profile, hours_between

FREEZE_AT = 4
HONEST_AT = 0
BEHAVIOUR = {"LEFT_AT_ONCE", "SEVERAL_STRANGERS", "SAME_PATTERN_EARLIER", "WOKE_UP", "OTHER_VICTIMS", "FROM_SUSPECT", "SMALL_GIFT_FIRST"}
ABOUT_THE_CLAIM = {"CALLER_DENIES", "CALLER_TRICKED", "STATEMENT", "UNUSUAL_FOR_PAYER", "FIRST_CONTACT", "OFFICER_CORRECTION"}


def _sign(name: str, points: int, text: str) -> dict:
    return {"name": name, "points": points, "text": text}


def _leaves_fast(p: Profile, arrival: dict) -> float:
    """Share of an arrival that left within 90 minutes."""
    out = sum(t["amount"] for t in p.tonight("OUT")
              if t["amount"] >= SMALL and t["at"] >= arrival["at"] and hours_between(arrival["at"], t["at"]) <= 1.5)
    return min(1.0, out / arrival["amount"]) if arrival["amount"] else 0


def _honest_business(p: Profile, amount: int) -> bool:
    """A shop or agent with its own steady past, for which this payment is not remarkable."""
    months = [m["in"] for m in p.past_months if m["in"]]
    return (p.type in ("BUSINESS", "AGENT") and len(months) >= 3 and min(months) > 0.3 * max(months)
            and amount <= 1.2 * p.usual_month)


def signs_of(p: Profile, arrival: dict, usual: tuple[int, int] | None, linked: list[str] = (),
             shared_phone: list[str] = ()) -> list[dict]:
    """arrival: the transfer that brought the reported money, as this account's own record shows it."""
    amount, signs = arrival["amount"], []
    known = p.dealt_before(arrival)
    earlier = p.history_with(arrival) if arrival.get("other") else []
    if known:
        signs.append(_sign("KNOWN_PAYER", -3, f"The payer has dealt with this account before ({len(earlier) or 'some'} earlier transfers)"))
    elif known is False:
        signs.append(_sign("FIRST_CONTACT", 1, "The payer never dealt with this account before tonight"))

    if gift := p.gift_before(arrival):
        signs.append(_sign("SMALL_GIFT_FIRST", 2, f"This account first sent the payer {gift:,} Tk and then received {amount:,} Tk: a small sum that wins trust, then a large one"))

    if _honest_business(p, amount):
        signs.append(_sign("HONEST_BUSINESS", -4, f"A {p.type.lower()} with a steady past: about {p.usual_month:,.0f} Tk a month, so {amount:,} Tk is ordinary"))
    elif p.usual_month and amount > 0.9 * p.usual_month:
        signs.append(_sign("FAR_ABOVE_OWN_PAST", 2, f"{amount:,} Tk in one payment; the account usually receives about {p.usual_month:,.0f} Tk in a whole month"))
    elif not p.usual_month:
        signs.append(_sign("NO_PAST", 1, "The account has no earlier months to compare with"))
    if usual and amount > usual[1]:
        signs.append(_sign("ABOVE_BANK_GUIDE", 1, f"Above the bank's usual largest payment for a {p.type.lower()} account ({usual[1]:,} Tk)"))

    share = _leaves_fast(p, arrival)
    if share >= 0.7:
        signs.append(_sign("LEFT_AT_ONCE", 3, f"{share:.0%} of it left again within 90 minutes"))
    others = {t.get("other") or t["ref"] for t in p.tonight("IN")
              if t["amount"] >= SMALL and t["ref"] != arrival["ref"] and p.dealt_before(t) is False}
    if others and p.type not in ("BUSINESS", "AGENT"):
        signs.append(_sign("SEVERAL_STRANGERS", 2, f"{len(others)} other first-time payer(s) sent larger amounts tonight"))
        if any(_leaves_fast(p, t) >= 0.7 for t in p.tonight("IN") if t["amount"] >= SMALL and t["at"] < arrival["at"]):
            signs.append(_sign("SAME_PATTERN_EARLIER", 2, "Earlier tonight, money from a stranger also left at once"))

    if p.usual_month and p.quiet_months >= 2:
        signs.append(_sign("WOKE_UP", 2, f"Almost unused before: no money came in for {p.quiet_months} of the last 3 months"))
    if p.record.get("sim_changed") and hours_between(p.record["sim_changed"], p.now) <= 72:
        signs.append(_sign("SIM_CHANGED", 1, "The SIM was changed in the last 72 hours (weak on its own)"))
    if shared_phone:
        signs.append(_sign("SHARED_PHONE", 1, "Same registered phone as " + ", ".join(shared_phone) + " in this trace (weak on its own)"))
    if linked:
        signs.append(_sign("OTHER_VICTIMS", 3, "Stolen money of another case reached this account too"))
    return signs


def study_fee_sign(p: Profile, paid_to: str) -> dict:
    """NB-C16: in the fee season students receive more, when the money goes on to a university."""
    return _sign("STUDY_FEE", -4, f"A student account that pays {paid_to}; the bank's circular allows larger amounts in the fee season")


def claim_sign(story: str) -> dict | None:
    """What the caller says counts a little. A quarrel counts a lot against freezing."""
    return {
        "UNAUTHORISED": _sign("CALLER_DENIES", 1, "The caller says they did not make this payment (a claim)"),
        "TRICKED": _sign("CALLER_TRICKED", 1, "The caller says they were tricked into paying (a claim)"),
        "QUARREL": _sign("QUARREL", -5, "The caller describes a quarrel over goods, a service or a loan, which is not theft"),
    }.get(story)


def apply_corrections(signs: list[dict], corrections: list[dict], account_type: str) -> list[dict]:
    """An officer's correction moves the score in later cases that look alike."""
    names = {s["name"] for s in signs}
    extra = []
    for c in corrections:
        features = c["features"] or {}
        old = set(features.get("signs", []))
        alike = len(names & old) / len(names | old) if names | old else 0
        if features.get("type") == account_type and alike >= 0.5:
            less = c["decision"] in ("FROZEN", "RELEASE_REFUSED")
            extra.append(_sign("OFFICER_CORRECTION", -2 if less else 2,
                               f"Officer correction no. {c['id']} on a similar case ({alike:.0%} same signs): {c['reason']}"))
    return extra[:2]


def verdict(signs: list[dict]) -> dict:
    score = sum(s["points"] for s in signs)
    against = any(s["points"] < 0 for s in signs)
    receiver = any(s["points"] > 0 and s["name"] not in ABOUT_THE_CLAIM for s in signs)
    return {"score": score, "signs": signs, "freeze": score >= FREEZE_AT and receiver,     # a caller's word alone never freezes
            "honest": against and score <= HONEST_AT,
            "unsure": not against and score < FREEZE_AT or against and score > HONEST_AT}


def only_amount(verdict: dict) -> bool:
    """Frozen for the size of the payment and the caller's word; the account itself did nothing a thief does."""
    return verdict["freeze"] and not BEHAVIOUR & {s["name"] for s in verdict["signs"]}


def payer_signs(payer: Profile | None, arrival: dict) -> list[dict]:
    """Does the payment look strange on the payer's side?"""
    if payer is None or payer.limited:
        return []
    past = [t["amount"] for t in payer.before(arrival["at"], "OUT")]
    if past and arrival["amount"] > 0.8 * max(past):
        return [_sign("UNUSUAL_FOR_PAYER", 1, f"Large for the payer too: their biggest earlier payment was {max(past):,} Tk")]
    return []
