"""A message that needs no case: thanks, a question, or the caller's own balance. It just gets a reply."""
from .. import store
from ..city.client import CityError
from ..llm.answers import answer
from . import texts
from .case import Case


class Enquiry(Case):
    KIND = "ENQUIRY"

    async def tick(self) -> None:
        if self.finished:
            return
        text = self.state.get("reply") or await self._write()
        self.state["reply"] = text
        self.save()
        try:
            await self.city.reply(self.message["id"], text)
        except CityError as problem:
            if problem.temporary:
                raise
            self.step("PROBLEM", f"The reply was refused: {problem.code}", failed=True)
        self.step("REPLY", "Replied to the caller", {"text": text})
        self.status = "CLOSED"
        self.state["outcome"] = "ANSWERED"
        store.save_case(self.id, outcome="ANSWERED", closed=self.run.now())

    async def _write(self) -> str:
        intent = self.claim["intent"]
        if intent == "ACCOUNT_INFO":
            lines = []
            for account in self.customer["accounts"]:
                record = await self.city.account(account)
                if record.get("balance") is not None:
                    lines.append(f"{account}: {record['balance']:,} Tk")
            self.step("DECISION", "The caller asks about their own account, so it may be shared", {"rule": "City Notice 2, 2.1"})
            return texts.to_caller("balance", self.language, lines=", ".join(lines))
        if intent == "QUESTION":
            found = await answer(self.llm, self.message["bank"], self.message["text"], self.run.now()[:10], self.id)
            self.step("DECISION", "Answered from the bank's own texts" if found["text"] else "No reliable source, so we say so",
                      {"sources": found["sources"]}, self.message["bank"])
            return found["text"] or texts.to_caller("no_answer", self.language)
        return texts.to_caller("thanks", self.language)
