"""Follow stolen money from account to account.

Money is mixed inside an account, so we need a rule for which money leaves first. We take "last in,
first out" from the moment the stolen money arrives: a thief moves it at once, and this never marks
more than was stolen. Payments under SMALL are everyday spending and are not followed.
"""
import heapq
from dataclasses import dataclass, field

from .profile import SMALL


@dataclass
class Place:
    """One account the money reached."""
    account: str
    received: int = 0
    left: int = 0                 # stolen money that should still be here
    arrivals: list[str] = field(default_factory=list)     # refs of the transfers that brought it
    hop: int = 0
    honest: bool = False          # an ordinary shop or person was paid: stop here
    assessment: dict | None = None


@dataclass
class Trace:
    stolen: int = 0
    places: dict[str, Place] = field(default_factory=dict)
    moves: list[dict] = field(default_factory=list)       # {ref, at, source, target, amount}
    cashed: int = 0

    @property
    def frontier(self) -> list[Place]:
        return [p for p in self.places.values() if p.left > 0 and not p.honest]

    def as_dict(self) -> dict:
        return {"stolen": self.stolen, "cashed": self.cashed, "moves": self.moves,
                "places": [{"account": p.account, "received": p.received, "left": p.left,
                            "honest": p.honest, "hop": p.hop} for p in self.places.values()]}


async def follow(city, reported: list[dict], assess, held_at=lambda account, moment: 0) -> Trace:
    """reported: transfer records taken from the victim. assess(account, transfer): is it suspicious?
    held_at(account, moment): money already frozen there, which can't leave any more.
    """
    trace = Trace()
    victims = {t["from_account"] for t in reported}
    queue: list[tuple] = []
    for t in reported:
        trace.stolen += t["amount"]
        heapq.heappush(queue, (t["at"], 0, t["ref"], t["from_account"], t["to_account"], t["amount"], 0))

    seen = {t["ref"] for t in reported}
    while queue:
        at, _, ref, source, target, amount, hop = heapq.heappop(queue)
        if source in trace.places:                        # money leaving a place we already know
            amount = min(amount, trace.places[source].left - held_at(source, at))
            if amount <= 0:
                continue
            trace.places[source].left -= amount
        trace.moves.append({"ref": ref, "at": at, "source": source, "target": target, "amount": amount})
        if target == "CASH":
            trace.cashed += amount
            continue
        if target in victims:                             # paid back
            trace.stolen -= amount
            continue
        place = trace.places.setdefault(target, Place(target, hop=hop))
        place.received += amount
        place.left += amount
        place.arrivals.append(ref)
        if len(place.arrivals) == 1 or not place.honest:
            place.assessment = await assess(target, ref)
            place.honest = place.assessment["honest"]
        if place.honest:
            continue
        for out in await city.transfers(target):
            if out["dir"] != "OUT" or out["at"] < at or out["amount"] < SMALL or out["ref"] in seen:
                continue
            seen.add(out["ref"])
            other = out.get("other") or (await city.transfer(out["ref"]))["to_account"]
            heapq.heappush(queue, (out["at"], 1, out["ref"], target, other, out["amount"], hop + 1))
    return trace
