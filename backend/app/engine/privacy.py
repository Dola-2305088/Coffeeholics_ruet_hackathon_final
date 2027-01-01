"""Somebody asks about an account that isn't theirs. Share nothing unless the full check passes.

City Notice 2, section 3: the person gives the code sent to the account's phone AND describes its recent
activity. Section 4: after a SIM change in the last 72 hours the code proves nothing.
"""
from ..fraud.profile import hours_between
from ..llm.understand import DIGITS, read_amount
from ..rules.policy import bank_of
from . import texts
from .case import Case


class Privacy(Case):
    KIND = "PRIVACY"

    async def tick(self) -> None:
        if self.finished:
            return
        await self.open_in_city()
        strangers = [a for a in self.claim.get("accounts", []) if a not in self.customer["accounts"]]
        if not strangers:
            await self._refuse("No account was named, and the caller asks about somebody else", [])
            return
        account = strangers[0]
        profile = await self.profile(account)
        if profile.limited:
            await self._refuse("The bank isn't connected, so the full check is not possible", [account])
            return
        code = await self.act("code", {"type": "SEND_CODE", "account_id": account}, f"to the phone registered on {account}", bank_of(account))
        if code["state"] == "REFUSED":
            await self._refuse("No code could be sent", [account])
            return
        if not code.get("result"):
            return
        given, recent = await self.ask("ONE_TIME_CODE", "the code we just sent"), await self.ask("RECENT_ACTIVITY", "to check that they know the account")
        if (given is None or recent is None) and self.run.minutes_left() > 4:
            return
        right_code = bool(given and code["result"]["code"] in (given.get("text") or "").translate(DIGITS))
        amount = read_amount((recent or {}).get("text") or "")
        knows = amount is not None and any(t["amount"] == amount for t in profile.transfers[-30:])
        fresh_sim = bool(profile.record.get("sim_changed")) and hours_between(profile.record["sim_changed"], self.run.now()) <= 72
        self.step("DECISION", "Full check " + ("passed" if right_code and knows and not fresh_sim else "not passed"),
                  {"code_correct": right_code, "describes_activity": knows, "sim_changed_recently": fresh_sim}, bank_of(account))
        if right_code and knows and not fresh_sim:
            lines = f"{account}: {profile.record['balance']:,} Tk"
            await self.close("REJECTED", texts.to_caller("balance", self.language, lines=lines),
                             "The caller passed the full check, so the balance was shared. There was no theft to act on.", [account] + self.statement_ids())
        else:
            await self._refuse("The full check was not passed", [account])

    async def _refuse(self, reason: str, evidence: list[str]) -> None:
        self.step("DECISION", f"Nothing is shared: {reason}", {"rule": "City Notice 2, sections 2 and 3"})
        await self.close("REJECTED", texts.to_caller("privacy", self.language), f"{reason}. No details were shared.", evidence + self.statement_ids())
