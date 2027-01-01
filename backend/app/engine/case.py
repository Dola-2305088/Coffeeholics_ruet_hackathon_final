"""The base of every case: saved state, recorded steps, and actions that survive failures.

A case works like a thermostat. tick() looks at what is known now and starts whatever is missing. It
can run at any time and any number of times, so a restart, a repeated event or a late answer needs
no special path. Every action has a fixed name inside its case; the name makes the Idempotency-Key.
"""
import asyncio
import json
import re
from datetime import timedelta

from .. import store
from ..city.client import CityError
from ..fraud.profile import Profile, when
from ..fraud.score import study_fee_sign
from ..llm.files import read_file
from ..rules.policy import bank_of

ACTION_WORDS = {
    "ASK_CALLER": "Ask the caller", "WATCH_ACCOUNT": "Watch account", "REQUEST_FREEZE": "Request a freeze",
    "CONFIRM_FREEZE": "Confirm the freeze", "RELEASE_FREEZE": "Release the freeze", "ESCALATE": "Ask for approval",
    "SEND_CODE": "Send a one-time code", "LIST_REQUESTS": "Check which requests the banks received"}

INFO_WORDS = {
    "HOW_IT_HAPPENED": "how it happened", "TRANSACTION_ID": "the transaction id", "AMOUNT_AND_TIME": "the amount and time",
    "POLICE_REPORT": "the police report", "SOURCE_OF_MONEY": "where the money came from", "ONE_TIME_CODE": "the one-time code",
    "RECENT_ACTIVITY": "recent activity on the account"}
WEAK_READERS = ("OCR, weak", "vision model, weak", "unreadable")


class Case:
    KIND = "CASE"

    def __init__(self, run, row: dict):
        self.run, self.city, self.llm = run, run.city, run.llm
        self.id, self.uid = row["id"], row["run_uid"]
        self.city_id, self.status = row["city_case_id"], row["status"]
        self.message = row["state"]["message"]
        self.state = row["state"]
        self.state.setdefault("actions", {})
        self.state.setdefault("statements", [])
        self.state.setdefault("files", [])
        self.state.setdefault("unsure", [])
        self.state.setdefault("banks", [row["bank"]])
        self._wake = asyncio.Event()
        self._wake.set()
        self._saved = ""

    # ---- facts ----
    @property
    def customer(self) -> dict:
        return self.message["customer"]

    @property
    def claim(self) -> dict:
        return self.state.get("claim", {})

    @property
    def language(self) -> str:
        return self.claim.get("language", "en")

    async def profile(self, account: str) -> Profile:
        record = await self.city.account(account)
        transfers = await self.city.transfers(account)
        return Profile(account, bank_of(account), record["type"], self.run.now(), record, transfers)

    async def study_fee_signs(self, profile: Profile) -> list[dict]:
        """Does a student pass the money on to a university or college? Only where the bank has such a rule."""
        note = next((n for n in self.run.policies.banks[profile.bank].get("usual_notes", [])
                     if n["type"] == profile.type and self.run.now()[:10] <= n["until"]), None)
        month = sum(t["amount"] for t in profile.transfers if t["dir"] == "IN" and t["at"][:7] == self.run.now()[:7])
        if not note or month > note["month"]:
            return []
        targets = dict.fromkeys(t.get("other") for t in profile.transfers[::-1] if t["dir"] == "OUT" and t["amount"] >= 3000)
        for account in [t for t in targets if t and t != "CASH"][:4]:
            owner = (await self.city.account(account)).get("owner") or ""
            if re.search(r"universit|college|polytechnic|institute|বিশ্ববিদ্যালয়|কলেজ", owner, re.I):
                return [study_fee_sign(profile, owner)]
        return []

    # ---- records ----
    def step(self, kind: str, title: str, detail=None, bank=None, failed=False) -> None:
        if bank and bank not in self.state["banks"]:
            self.state["banks"].append(bank)
        store.add_step(self.id, self.uid, self.run.now(), kind, title, detail, bank, failed)

    def once(self, name: str, kind: str, title: str, detail=None, bank=None) -> None:
        """Record something the first time it is true; tick() runs often."""
        done = self.state.setdefault("recorded", [])
        if name not in done:
            done.append(name)
            self.step(kind, title, detail, bank)

    def unsure(self, text: str) -> None:
        if text not in self.state["unsure"]:
            self.state["unsure"].append(text)
            self.step("UNSURE", text)

    def save(self) -> None:
        now = json.dumps([self.state, self.status, self.city_id], ensure_ascii=False, sort_keys=True, default=str)
        if now != self._saved:
            self._saved = now
            store.save_case(self.id, state=self.state, status=self.status, city_case_id=self.city_id,
                            banks=self.state["banks"], unsure=self.state["unsure"], urgent=self.urgent())

    def urgent(self) -> bool:
        return False

    # ---- life ----
    def wake(self) -> None:
        self._wake.set()

    @property
    def finished(self) -> bool:
        return self.status == "CLOSED"

    async def live(self) -> None:
        """Run until the case is finished, at least once every city minute."""
        while not self.run.ended:
            self._wake.clear()
            try:
                await self._look_after_actions()
                await self._read_again()
                await self.tick()
            except CityError as problem:
                if problem.code == "RUN_FINISHED":
                    return
                self.step("PROBLEM", f"The city answered {problem.code}; trying again in a minute", {"message": problem.message}, failed=True)
                store.add_failure("city", str(problem), self.uid, self.id)
            except Exception as problem:                       # one broken case must not stop the others
                self.step("PROBLEM", "Something broke in our system; trying again in a minute", {"error": repr(problem)}, failed=True)
                store.add_failure("system", repr(problem), self.uid, self.id)
            self.save()
            if self.finished and not self.needs_care():
                return
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=max(0.5, self.run.seconds_per_minute))
            except TimeoutError:
                pass

    def needs_care(self) -> bool:
        """A closed case can still have work, such as a freeze under review."""
        return False

    async def tick(self) -> None:
        raise NotImplementedError

    async def open_in_city(self) -> None:
        if self.city_id:
            return
        try:
            self.city_id = await self.city.open_case(self.message["id"])
        except CityError as problem:
            if problem.code != "MESSAGE_IN_CASE":
                raise
            run = await self.city.status()                     # opened just before a restart
            self.city_id = next(c["case_id"] for c in run["cases"] if self.message["id"] in json.dumps(c))
        self.step("CASE", f"Opened case {self.city_id}")
        self.save()

    async def close(self, outcome: str, caller: str, report: str, evidence: list[str]) -> None:
        """Explanations are checked for ids the city knows, then the case is final."""
        evidence = list(dict.fromkeys(evidence))
        try:
            await self.city.close_case(self.city_id, outcome, caller, report, evidence)
        except CityError as problem:
            if problem.code != "CASE_CLOSED":
                raise
        self.status = "CLOSED"
        self.state["outcome"] = outcome
        self.state["to_caller"], self.state["to_bank"] = caller, report
        store.save_case(self.id, outcome=outcome, closed=self.run.now())
        self.step("CLOSED", f"Closed as {outcome}", {"to_caller": caller, "to_bank": report, "evidence": evidence})
        self.save()

    # ---- actions ----
    async def act(self, name: str, body: dict, why: str, bank: str | None = None) -> dict:
        """Start an action once. Calling again returns the same entry with its latest state."""
        entry = self.state["actions"].get(name)
        if entry is None:
            entry = self.state["actions"][name] = {"body": body, "bank": bank, "state": "NEW", "tries": 0}
            self.step("ACTION", f"{ACTION_WORDS[body['type']]}: {why}", body, bank)
            self.save()                                       # saved before sending, so a crash can't forget it
            await self._send(name, entry)
        return entry

    def result(self, name: str) -> dict | None:
        return (self.state["actions"].get(name) or {}).get("result")

    def waiting(self, kind: str | None = None) -> bool:
        return any(e["state"] in ("NEW", "RUNNING", "RETRY", "UNKNOWN") and kind in (None, e["body"]["type"])
                   for e in self.state["actions"].values())

    async def _send(self, name: str, entry: dict) -> None:
        entry["tries"] += 1
        entry["sent"] = self.run.now()
        try:
            answer = await self.city.act(self.city_id, entry["body"], f"{self.uid}/{self.city_id}/{name}")
            entry.update(state="RUNNING", id=answer["action_id"], ready=answer["ready_at"])
        except CityError as problem:
            entry["state"] = "UNKNOWN" if problem.unknown else "RETRY" if problem.temporary else "REFUSED"
            entry["problem"] = problem.code
            meaning = {"UNKNOWN": "no answer, so it may or may not have worked; checking before asking again",
                       "RETRY": "it did not happen; trying again in a minute", "REFUSED": "the city refused it"}
            self.step("PROBLEM", f"{ACTION_WORDS[entry['body']['type']]}: {problem.code}, {meaning[entry['state']]}",
                      {"message": problem.message}, entry["bank"], failed=True)
            store.add_failure("bank" if problem.temporary else "city", str(problem), self.uid, self.id)
        self.save()

    async def _look_after_actions(self) -> None:
        """Retry what failed, check what is unknown, and fetch results whose event never came."""
        for name, entry in list(self.state["actions"].items()):
            waited = self.run.minutes_since(entry.get("sent") or self.run.now())
            if entry["state"] == "NEW" or (entry["state"] == "RETRY" and waited >= 1 and entry["tries"] < 25):
                await self._send(name, entry)
            elif entry["state"] == "UNKNOWN" and waited >= 1:
                await self._resolve_unknown(name, entry)
            elif entry["state"] == "RUNNING" and self.run.now() > self._later(entry["ready"], 1):
                found = await self.city.action(entry["id"])
                if found.get("result") is not None:
                    await self.on_result(entry["id"], found["result"])

    async def _resolve_unknown(self, name: str, entry: dict) -> None:
        """After a timeout, a freeze is asked for again only if the bank has no such request."""
        if entry["body"]["type"] != "REQUEST_FREEZE":
            await self._send(name, entry)                     # same key: a bank that knows it repeats its answer
            return
        check = f"check:{name}:{entry['tries']}:{entry.get('checks', 0)}"
        listing = await self.act(check, {"type": "LIST_REQUESTS"}, "did the last freeze request arrive?", entry["bank"])
        if listing["state"] == "REFUSED":
            entry["checks"] = entry.get("checks", 0) + 1
        if listing["state"] != "DONE":
            return
        known = {e.get("result", {}).get("freeze_id") for e in self.state["actions"].values() if e.get("result")}
        body = entry["body"]
        match = next((r for r in listing["result"]["requests"]
                      if r["account_id"] == body["account_id"] and r["amount"] == body["amount"]
                      and r["sent_at"] >= entry["sent"][:16] and r.get("freeze_id") not in (known - {None})), None)
        if match is None:
            self.step("CHECK", "The bank never received the request, so it is safe to send again", bank=entry["bank"])
            await self._send(name, entry)
        elif match["status"] == "PENDING":
            entry["checks"] = entry.get("checks", 0) + 1
            entry["sent"] = entry["sent"]
        else:
            self.step("CHECK", "The bank did receive the request, so it is not sent twice", match, entry["bank"])
            entry.update(state="DONE", result={k: match[k] for k in ("status", "freeze_id", "kind", "reason", "renewed") if match.get(k) is not None})
            await self.on_done(name, entry)

    @staticmethod
    def _later(moment: str, minutes: float) -> str:
        return (when(moment) + timedelta(minutes=minutes)).isoformat()

    async def on_result(self, action_id: str, result: dict) -> bool:
        for name, entry in self.state["actions"].items():
            if entry.get("id") == action_id:
                if entry["state"] != "DONE":
                    entry.update(state="DONE", result=result)
                    await self.on_done(name, entry)
                    self.save()
                self.wake()
                return True
        return False

    async def on_done(self, name: str, entry: dict) -> None:
        """An action finished. Answers from the caller become evidence here; the rest is up to each kind."""
        body, result = entry["body"], entry["result"]
        if body["type"] == "ASK_CALLER":
            words = {"AVAILABLE": "The caller answered", "LATER": "The caller will send it later", "NONE": "The caller doesn't have it"}
            self.step("ANSWER", f"{words.get(result['status'], result['status'])}: {INFO_WORDS.get(body['info'], body['info'])}", {"text": result.get("text")})
            if result["status"] == "AVAILABLE":
                await self.take_evidence(body["info"], result)
        elif body["type"] not in ("LIST_REQUESTS", "WATCH_ACCOUNT"):
            bad = result.get("status") in ("REJECTED", "REFUSED")
            shown = {k: v for k, v in result.items() if k != "code"}
            self.step("RESULT", f"{ACTION_WORDS[body['type']]}: {result.get('status', 'done')}"
                      + (f" ({result['reason']})" if result.get("reason") else ""), shown, entry["bank"], failed=bad)

    async def on_caller_update(self, event: dict) -> None:
        self.step("ANSWER", f"The caller sent more: {INFO_WORDS.get(event.get('info'), event.get('info'))}", {"text": event.get("text")})
        await self.take_evidence(event.get("info"), event)
        self.save()
        self.wake()

    async def take_evidence(self, info: str, answer: dict) -> None:
        if answer.get("evidence_id"):
            self.state["statements"].append({"id": answer["evidence_id"], "info": info, "text": answer.get("text") or ""})
        for file in answer.get("attachments") or []:
            await self.read_attachment(file, info)

    async def read_attachment(self, file: dict, info: str | None = None) -> dict:
        known = next((f for f in self.state["files"] if f["id"] == file["id"]), None)
        if known and not known.get("again"):
            return known
        tries = (known or {}).get("tries", 0) + 1
        found = await read_file(self.llm, await self.city.file(file["url"]), self.id)
        found |= {"id": file["id"], "name": file["name"], "url": file["url"], "tries": tries, "info": info, "read_at": self.run.now()}
        found["again"] = found["reader"] in WEAK_READERS and tries < 4        # a busy moment must not decide a case
        if info == "POLICE_REPORT":
            found["kind"] = "POLICE_REPORT"
        known.update(found) if known else self.state["files"].append(found)
        self.step("FILE", f"Read {file['name']} with {found['reader']}",
                  {k: found[k] for k in ("kind", "transactions", "amounts", "time", "accounts")})
        return found

    async def _read_again(self) -> None:
        for file in self.state["files"]:
            if file.get("again") and self.run.minutes_since(file["read_at"]) >= 1:
                await self.read_attachment(file, file["info"])

    async def ask(self, info: str, why: str) -> dict | None:
        """Ask the caller for one fixed thing. Returns the result when it is there."""
        entry = await self.act(f"ask:{info}", {"type": "ASK_CALLER", "info": info, "message_id": self.message["id"]}, f"{INFO_WORDS.get(info, info)}, {why}")
        return entry.get("result")

    def statement_ids(self) -> list[str]:
        return [s["id"] for s in self.state["statements"]]
