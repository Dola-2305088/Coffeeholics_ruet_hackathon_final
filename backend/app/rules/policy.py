"""Which document allows a freeze, and what it needs. Plain code over data/policies.json.

Pure functions: no network, no LLM, so every money rule can be tested on its own.
"""
import copy
import json
from dataclasses import dataclass, field

from ..config import DATA

BASE = json.loads((DATA / "policies.json").read_text("utf-8"))["banks"]
PREFIX = {"BC": "BCB", "DW": "DOEL", "NB": "NEON", "OH": "OHB", "SK": "SKY"}


def bank_of(account: str) -> str:
    return PREFIX.get(account.split("-")[0], "")


def bank_name(bank: str) -> str:
    return BASE.get(bank, {}).get("name", bank)


@dataclass
class Plan:
    """What to send for one freeze, or what is still missing before it can be sent."""
    basis: str
    kind: str
    amounts: list[int]
    channel: str | None
    missing: list[str] = field(default_factory=list)
    source: str = ""

    @property
    def ready(self) -> bool:
        return not self.missing


class Policies:
    """The rules in force in one run: the library plus the changes that run has sent."""

    def __init__(self, changes: list[dict] | None = None):
        self.banks = copy.deepcopy(BASE)
        for change in changes or []:
            self.apply(change)

    def apply(self, change: dict) -> None:
        """A change replaces the lanes that stood on the withdrawn document."""
        rules = self.banks[change["bank"]]
        kept = [lane for lane in rules["lanes"] if lane["basis"] != change["withdrawn"]]
        rules["lanes"] = kept + change["lanes"]

    def lane(self, bank: str, basis: str) -> dict | None:
        return next((lane for lane in self.banks[bank]["lanes"] if lane["basis"] == basis), None)

    def plan_freeze(self, bank: str, amount: int, have: set[str], clock: str) -> Plan:
        """Prefer a lane we can use now; among those a permanent freeze; else the one missing least."""
        plans = [self._plan(lane, amount, have, clock) for lane in self.banks[bank]["lanes"]]
        return min(plans, key=lambda p: (len(p.missing), p.kind != "PERMANENT"))

    def _plan(self, lane: dict, amount: int, have: set[str], clock: str) -> Plan:
        needs = list(lane["needs"])
        if lane.get("police_above") is not None and amount > lane["police_above"]:
            needs.append("POLICE_REPORT")
        if lane.get("approval_above") is not None and amount > lane["approval_above"]:
            needs.append("APPROVAL")
        limit = lane.get("per_request") or amount
        amounts = [limit] * (amount // limit) + ([amount % limit] if amount % limit else [])
        return Plan(lane["basis"], lane["kind"], amounts, self._channel(lane, clock),
                    [n for n in needs if n not in have], lane["source"])

    def confirm_missing(self, bank: str, basis: str, amount: int, have: set[str]) -> list[str] | None:
        """What a confirmation under this document still lacks. None: the document has no rule for it."""
        lane = self.lane(bank, basis)
        if not lane:
            return None
        rule = lane.get("confirm") or lane
        needs = list(rule["needs"])
        if rule.get("police_above") is not None and amount > rule["police_above"]:
            needs.append("POLICE_REPORT")
        return [n for n in needs if n not in have]

    @staticmethod
    def _channel(lane: dict, clock: str) -> str | None:
        """clock is HH:MM. The window crosses midnight."""
        night = lane.get("night")
        if night and (clock >= night["from"] or clock < night["to"]):
            return night["channel"]
        return None

    def release_needs(self, bank: str) -> tuple[list[str], str]:
        rule = self.banks[bank]["release"]
        return rule["needs"], rule["source"]

    def usual(self, bank: str, account_type: str) -> tuple[int, int] | None:
        """(usual total received in a month, usual largest payment), or None for a business."""
        figures = self.banks[bank]["usual"].get(account_type)
        return tuple(figures) if figures else None
