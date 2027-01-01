"""What is normal for one account, from its own records."""
from dataclasses import dataclass, field
from datetime import datetime

NIGHT_HOURS = 12          # "tonight" = the last 12 hours
SAME_EVENT_HOURS = 1       # payments this close together are one event, not a history
GIFT_DAYS, GIFT_SHARE = 30, 0.25      # a small gift: recent, and at most a quarter of what was sent back
SMALL = 1500              # everyday payments; below this a transfer is not followed


def when(text: str) -> datetime:
    return datetime.fromisoformat(text)


def hours_between(a: str, b: str) -> float:
    return (when(b) - when(a)).total_seconds() / 3600


@dataclass
class Profile:
    account: str
    bank: str
    type: str
    now: str
    record: dict
    transfers: list[dict] = field(default_factory=list)      # oldest first

    @property
    def limited(self) -> bool:
        return self.record.get("view") == "LIMITED"

    @property
    def owner(self) -> str | None:
        return self.record.get("owner")

    @property
    def age_days(self) -> int:
        opened = datetime.fromisoformat(self.record["opened"])
        return (when(self.now).replace(tzinfo=None) - opened).days

    @property
    def past_months(self) -> list[dict]:
        """All months except the current one: tonight must not count as its own history."""
        return [m for m in self.record.get("monthly", []) if m["month"] != self.now[:7]]

    @property
    def usual_month(self) -> float:
        active = [m["in"] for m in self.past_months if m["in"]]
        return sum(active) / len(active) if active else 0

    @property
    def quiet_months(self) -> int:
        """Of the last three finished months, how many had no money in at all."""
        year, month = int(self.now[:4]), int(self.now[5:7])
        recent = []
        for back in (1, 2, 3):
            index = year * 12 + month - 1 - back
            recent.append(f"{index // 12}-{index % 12 + 1:02}")
        busy = {m["month"] for m in self.past_months if m["in"]}
        opened = self.record["opened"][:7]
        return sum(1 for m in recent if m not in busy and m > opened)

    def tonight(self, direction: str) -> list[dict]:
        return [t for t in self.transfers if t["dir"] == direction
                and 0 <= hours_between(t["at"], self.now) <= NIGHT_HOURS]

    def before(self, moment: str, direction: str = "IN") -> list[dict]:
        return [t for t in self.transfers if t["dir"] == direction and t["at"] < moment]

    def dealings_with(self, other: str, before: str) -> list[dict]:
        return [t for t in self.transfers if t.get("other") == other and t["at"] < before]

    def history_with(self, transfer: dict) -> list[dict]:
        """Earlier dealings with the other side. Several payments in the same hour are one event."""
        return [t for t in self.dealings_with(transfer["other"], transfer["at"])
                if t["dir"] != transfer["dir"] or hours_between(t["at"], transfer["at"]) > SAME_EVENT_HOURS]

    def gift_before(self, transfer: dict) -> int:
        """Small sums the receiver sent first to win trust: everything between the two is recent and small beside this payment."""
        earlier = self.history_with(transfer) if transfer.get("other") else []
        gifts = sum(t["amount"] for t in earlier if t["dir"] != transfer["dir"])
        recent = all(hours_between(t["at"], transfer["at"]) <= GIFT_DAYS * 24 for t in earlier)
        return gifts if recent and sum(t["amount"] for t in earlier) <= GIFT_SHARE * transfer["amount"] else 0

    def dealt_before(self, transfer: dict) -> bool | None:
        """Is there a real history with the other side? A small gift is none. None: the bank does not say."""
        if "other" in transfer:
            return bool(self.history_with(transfer)) and not self.gift_before(transfer)
        return transfer.get("dealt_before")
