"""The bank documents, prepared once by scripts/prepare_library.py and shipped with the code."""
import json

from ..config import DATA


class Library:
    def __init__(self):
        path = DATA / "library.json"
        self.documents: list[dict] = json.loads(path.read_text("utf-8")) if path.exists() else []

    def in_force(self, bank: str, day: str) -> list[dict]:
        """City Notice 1: only the five banks and the city issue rules, and not before the effective date."""
        replaced = {d["replaces"] for d in self.documents if d["replaces"] and d["effective"] <= day}
        return [d for d in self.documents if d["issuer"] in (bank, "CITY") and d["effective"] <= day and d["id"] not in replaced]

    def published(self, bank: str, day: str) -> list[dict]:
        """For answering questions: also news about a change that starts soon."""
        replaced = {d["replaces"] for d in self.documents if d["replaces"] and d["effective"] <= day}
        return [d for d in self.documents if d["issuer"] in (bank, "CITY") and d["issued"] <= day and d["id"] not in replaced]

    def of_bank(self, bank: str) -> list[dict]:
        return [d for d in self.documents if d["issuer"] in (bank, "CITY")]


library = Library()
