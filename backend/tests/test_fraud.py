import asyncio

from app.fraud import score
from app.fraud.profile import Profile
from app.fraud.trace import follow

NOW = "2027-01-01T23:10:00+06:00"


def at(clock):
    return f"2027-01-01T{clock}:00+06:00"


def months(amount, names=("2026-10", "2026-11", "2026-12")):
    return [{"month": m, "in": amount, "out": amount, "count": 5} for m in names]


def profile(kind="PERSONAL", monthly=None, transfers=(), **record):
    record = {"opened": "2022-01-01", "monthly": months(10000) if monthly is None else monthly, "view": "FULL"} | record
    return Profile("DW-1", "DOEL", kind, NOW, record, list(transfers))


def arrival(amount, other="BC-9", clock="23:00", ref="TX-1"):
    return {"ref": ref, "at": at(clock), "dir": "IN", "amount": amount, "other": other, "memo": ""}


def decide(p, a, usual=(70000, 45000), **more):
    return score.verdict(score.signs_of(p, a, usual, **more))


def test_money_that_leaves_at_once_is_suspicious():
    a = arrival(20000)
    out = {"ref": "TX-2", "at": at("23:05"), "dir": "OUT", "amount": 20000, "other": "CASH"}
    assert decide(profile(transfers=[a, out]), a)["freeze"]


def test_honest_shop_is_not_frozen_even_for_stolen_money():
    a = arrival(18000)
    verdict = decide(profile("BUSINESS", months(50000), [a]), a)
    assert verdict["honest"] and not verdict["freeze"]


def test_no_single_sign_is_enough():
    a = arrival(5000)
    for p in (profile(transfers=[a], sim_changed="2027-01-01T10:00:00+06:00"), profile(monthly=[], transfers=[a])):
        assert not decide(p, a)["freeze"]


def test_known_payer_speaks_against_theft():
    old = arrival(5000, clock="20:00", ref="TX-0")
    a = arrival(18000)
    assert not decide(profile(transfers=[old, a]), a)["freeze"]


def test_officer_correction_changes_a_similar_case_only():
    a = arrival(20000)
    signs = score.signs_of(profile(transfers=[a]), a, (70000, 15000))
    fix = {"id": 1, "decision": "FROZEN", "reason": "family", "features": {"type": "PERSONAL", "signs": [s["name"] for s in signs]}}
    assert score.apply_corrections(signs, [fix], "PERSONAL")[0]["points"] == -2
    assert not score.apply_corrections(signs, [fix], "STUDENT")


class City:
    """Just enough of the API for tracing."""
    def __init__(self, moves):
        self.moves = [dict(zip(("ref", "clock", "a", "b", "amount"), m)) for m in moves]

    async def transfers(self, account):
        found = []
        for m in self.moves:
            if account in (m["a"], m["b"]):
                out = m["a"] == account
                found.append({"ref": m["ref"], "at": at(m["clock"]), "dir": "OUT" if out else "IN", "amount": m["amount"], "other": m["b"] if out else m["a"]})
        return found


def trace(moves, honest=(), held=lambda account, moment: 0):
    async def assess(account, ref):
        return {"honest": account in honest, "freeze": True}
    first = dict(zip(("ref", "clock", "a", "b", "amount"), moves[0]))
    reported = [{"ref": first["ref"], "at": at(first["clock"]), "from_account": first["a"], "to_account": first["b"], "amount": first["amount"]}]
    return asyncio.run(follow(City(moves), reported, assess, held))


def test_trace_splits_and_joins():
    t = trace([("T1", "23:01", "V", "A", 50000), ("T2", "23:02", "A", "B", 30000), ("T3", "23:03", "A", "C", 20000),
               ("T4", "23:04", "B", "D", 30000), ("T5", "23:05", "C", "D", 20000)])
    assert {p.account: p.left for p in t.frontier} == {"D": 50000}


def test_trace_never_marks_more_than_was_stolen():
    t = trace([("T1", "23:01", "V", "A", 10000), ("T2", "23:05", "A", "B", 60000)])
    assert t.places["B"].left == 10000


def test_trace_stops_at_an_honest_shop():
    t = trace([("T1", "23:01", "V", "A", 10000), ("T2", "23:02", "A", "SHOP", 10000), ("T3", "23:03", "SHOP", "X", 9000)], honest=("SHOP",))
    assert not t.frontier and "X" not in t.places


def test_frozen_money_is_not_counted_as_taken():
    t = trace([("T1", "23:01", "V", "A", 10000), ("T2", "23:30", "A", "CASH", 2000)], held=lambda a, m: 10000)
    assert t.cashed == 0 and t.places["A"].left == 10000


def test_the_callers_word_alone_never_freezes():
    signs = [{"name": n, "points": 1, "text": ""} for n in ("FIRST_CONTACT", "CALLER_DENIES", "STATEMENT", "UNUSUAL_FOR_PAYER")]
    assert not score.verdict(signs)["freeze"]
    assert score.verdict(signs + [{"name": "LEFT_AT_ONCE", "points": 3, "text": ""}])["freeze"]


def moved(amount, out, clock, ref, other="BC-9", day="01"):
    return {"ref": ref, "at": f"2027-01-{day}T{clock}:00+06:00", "dir": "OUT" if out else "IN", "amount": amount, "other": other, "memo": ""}


def names(p, a):
    return {s["name"] for s in score.signs_of(p, a, (70000, 45000))}


def test_a_small_gift_before_a_large_payment_is_a_sign_and_no_friendship():
    a = arrival(20000)
    p = profile(monthly=months(60000), transfers=[moved(500, True, "22:30", "TX-0"), a])
    assert "SMALL_GIFT_FIRST" in names(p, a) and "KNOWN_PAYER" not in names(p, a)
    told = score.signs_of(p, a, (70000, 45000)) + [score.claim_sign("TRICKED")]
    assert score.verdict(told)["freeze"]                       # the money is still there: no cash-out is needed


def test_old_friends_and_equal_payments_are_no_small_gift():
    a = arrival(20000)
    old = {**moved(500, True, "22:30", "TX-0"), "at": "2026-06-01T12:00:00+06:00"}
    assert "KNOWN_PAYER" in names(profile(transfers=[old, a]), a)
    assert "KNOWN_PAYER" in names(profile(transfers=[moved(15000, True, "20:00", "TX-0"), a]), a)


def test_an_honest_shop_that_gave_a_refund_is_not_frozen():
    a = arrival(18000)
    p = profile("BUSINESS", months(50000), [moved(500, True, "22:30", "TX-0"), a])
    assert not score.verdict(score.signs_of(p, a, None) + [score.claim_sign("TRICKED")])["freeze"]


def test_two_payments_of_one_theft_are_no_history():
    first, second = arrival(20000, clock="23:00"), arrival(20000, clock="23:04", ref="TX-2")
    assert "KNOWN_PAYER" not in names(profile(transfers=[first, second]), second)


def test_money_that_stays_in_a_strange_account_is_still_found():
    a = arrival(40000)
    signs = score.signs_of(profile(transfers=[a]), a, (70000, 45000)) + [score.claim_sign("UNAUTHORISED")]
    verdict = score.verdict(signs)
    assert verdict["freeze"] and score.only_amount(verdict)


def test_a_normal_first_sale_is_not_frozen_on_a_report_alone():
    a = arrival(9000)
    p = profile(monthly=months(40000), transfers=[a])
    signs = score.signs_of(p, a, (70000, 45000)) + [score.claim_sign("UNAUTHORISED"), {"name": "STATEMENT", "points": 1, "text": ""}, {"name": "UNUSUAL_FOR_PAYER", "points": 1, "text": ""}]
    assert not score.verdict(signs)["freeze"]
