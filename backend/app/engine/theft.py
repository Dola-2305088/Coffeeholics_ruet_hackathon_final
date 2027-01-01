"""A report of stolen money: find the payment, follow the money, freeze it, and keep it frozen."""
from .. import store
from ..fraud import score
from ..fraud.profile import SMALL, hours_between
from ..fraud.trace import Place, Trace, follow
from ..city.client import CityError
from ..llm.understand import REF, read_with_words, understand
from ..rules.policy import bank_name, bank_of
from . import texts
from .case import Case

RELATED_MINUTES = 30        # payments this close to the reported one may belong to the same theft
PATIENCE = 40               # city minutes we watch an account that we are not sure about
CLOSE_BEFORE_END = 4        # city minutes before the run ends


class Theft(Case):
    KIND = "THEFT"

    def urgent(self) -> bool:
        trace = self.state.get("trace") or {}
        return self.status == "OPEN" and any(p["left"] > 0 and not p["honest"] for p in trace.get("places", []))

    def needs_care(self) -> bool:
        return any(f["status"] == "UNDER_REVIEW" for f in self.freezes())

    def freezes(self) -> list[dict]:
        return self.state.setdefault("freezes", [])

    # ---- one look at the case ----
    async def tick(self) -> None:
        if self.finished:
            await self._keep_freezes()
            return
        await self.open_in_city()
        if not self.state.get("reported") and not await self._find_payment():
            return
        if await self._already_handled():
            return
        await self.ask("HOW_IT_HAPPENED", "to hear the story and to have a statement")
        await self._reread_story()
        await self._find_related()
        trace = await self._trace()
        for place in trace.frontier:
            await self._protect(place)
        await self._keep_freezes()
        await self._finish(trace)

    # ---- 1. which payment ----
    async def _find_payment(self) -> bool:
        """From the message, a file, or the caller's own records. Otherwise ask."""
        for file in self.message.get("attachments") or []:
            await self.read_attachment(file)
        refs = [self.message.get("transfer_ref")] + self.claim.get("refs", [])
        refs += [t for f in self.state["files"] for t in f["transactions"]]
        for statement in self.state["statements"]:
            refs += REF.findall(statement["text"])
        for ref in dict.fromkeys(r for r in refs if r):
            if await self._use_reference(ref):
                return True
        if self.claim.get("about") != "OTHER" and await self._match_own_records():
            return True
        twin = self.run.same_theft(self)
        if twin:
            await self._join(twin)
            return False
        await self.ask("TRANSACTION_ID", "because the message doesn't say which payment")
        if self.result("ask:TRANSACTION_ID"):
            await self.ask("AMOUNT_AND_TIME", "to look for the payment in the records")
        if not self.waiting("ASK_CALLER") and (self.age() > PATIENCE or self._near_end()):
            self.unsure("The reported payment could not be found")
            name = "third_party" if self.claim.get("about") == "OTHER" else "not_found"
            await self.close("REJECTED", texts.to_caller(name, self.language),
                             "No matching payment was found in the caller's records, so nothing was frozen.",
                             self.statement_ids())
        return False

    async def _use_reference(self, ref: str) -> bool:
        try:
            transfer = await self.city.transfer(ref)
        except CityError as problem:
            if problem.status == 404:
                self.once(f"bad:{ref}", "CHECK", f"{ref} doesn't exist in the records")
                return False
            raise
        own = transfer["from_account"] in self.customer["accounts"]
        if not own and transfer["to_account"] in self.customer["accounts"]:
            self.once(f"in:{ref}", "CHECK", f"{ref} came into the caller's account, so it isn't money they lost")
            return await self._sent_back(transfer)
        self._report([transfer], "the caller's own payment" if own else "a payment from somebody else's account, reported by a third person")
        self.state["third_party"] = not own
        claimed = self.claim.get("amount")
        if claimed and claimed != transfer["amount"]:
            self.once("amount", "CHECK", f"The caller says {claimed:,} Tk, the record says {transfer['amount']:,} Tk. We follow the record")
        return True

    async def _sent_back(self, gift: dict) -> bool:
        """The caller names money they received. Did they then send more to the same account?"""
        profile = await self.profile(gift["to_account"])
        sent = [t for t in profile.tonight("OUT") if t.get("other") == gift["from_account"] and t["at"] > gift["at"] and t["amount"] > gift["amount"]]
        if not sent:
            return False
        self.unsure("The caller named money they received; we followed what they then sent to the same account")
        self._report([await self.city.transfer(t["ref"]) for t in sent], "sent after receiving a smaller sum from the same account")
        return True

    async def _match_own_records(self) -> bool:
        claimed = self.claim.get("amount")
        amounts = {claimed} | {a for f in self.state["files"] for a in f["amounts"]}
        for s in self.state["statements"]:
            amounts.add(read_with_words(s["text"])["amount"])
        found = []
        for account in self.customer["accounts"]:
            profile = await self.profile(account)
            found += [t for t in profile.tonight("OUT") if t["amount"] in amounts]
        if len(found) != 1:
            return False
        self.unsure("The payment was found by its amount in the caller's records, not by its id")
        self._report([await self.city.transfer(found[0]["ref"])], "matched by amount")
        return True

    def _report(self, transfers: list[dict], how: str) -> None:
        known = self.state.setdefault("reported", [])
        known += [t for t in transfers if t["ref"] not in {k["ref"] for k in known}]
        for t in transfers:
            self.step("CHECK", f"Payment {t['ref']}: {t['amount']:,} Tk from {t['from_account']} to {t['to_account']} ({how})", t, bank_of(t["from_account"]))
        store.save_case(self.id, title=f"{sum(t['amount'] for t in known):,} Tk from {known[0]['from_account']}")

    async def _already_handled(self) -> bool:
        twin = self.run.same_theft(self)
        if not twin:
            return False
        await self._join(twin)
        return True

    async def _join(self, twin: "Theft") -> None:
        """Several people can write about one theft. One case does the work; the others point to it."""
        twin.step("LINK", f"Another message about the same theft arrived ({self.message['id']}), case {self.city_id}", {"case": self.id})
        twin.state.setdefault("reporters", []).append(self.id)
        self.state["duplicate_of"] = twin.id
        same_person = self.customer["id"] == twin.customer["id"]
        name = "duplicate" if same_person else "third_party"
        await self.close("DUPLICATE", texts.to_caller(name, self.language),
                         f"Case {twin.city_id} already covers this theft.",
                         [t["ref"] for t in self.state.get("reported", [])] + self.statement_ids())

    # ---- 2. the whole theft ----
    async def _reread_story(self) -> None:
        """The answer to HOW_IT_HAPPENED is usually clearer than the first message."""
        answer = next((s for s in self.state["statements"] if s["info"] == "HOW_IT_HAPPENED"), None)
        if answer and not self.state.get("story_read"):
            read = await understand(self.llm, answer["text"], self.id)
            self.state["story_read"] = True
            weak = read["reader"] != "LLM" and read["story"] == "QUARREL" and self.claim.get("story") in ("UNAUTHORISED", "TRICKED")
            if weak:
                self.unsure("The story mentions goods or a seller, but only the word lists read it, so the first claim still counts")
            elif read["story"] != "UNCLEAR":
                self.state["claim"]["story"] = read["story"]
            self.state["claim"]["several"] = self.claim.get("several") or read["several"]
            self.step("UNDERSTAND", f"The story reads as: {read['story']}", {"reader": read["reader"], "unsure": read["unsure"]})

    async def _find_related(self) -> None:
        """A thief often empties an account in several payments. Each is judged on its own."""
        first = self.state["reported"][0]
        profile = await self.profile(first["from_account"])
        if profile.limited:
            return
        known = {t["ref"] for t in self.state["reported"]}
        for t in profile.tonight("OUT"):
            close = abs(hours_between(first["at"], t["at"])) * 60 <= RELATED_MINUTES
            if t["ref"] in known or t["amount"] < SMALL or not close or t["other"] == "CASH" or profile.dealt_before(t):
                continue
            verdict = await self._assess(t["other"], t["ref"])
            if verdict["score"] >= score.FREEZE_AT:
                self._report([await self.city.transfer(t["ref"])], "same account, same half hour, and a suspicious receiver")
                if not self.claim.get("several"):
                    self.unsure(f"The caller did not mention {t['ref']}; we added it because it fits the same pattern")

    # ---- 3. where the money is ----
    async def _assess(self, account: str, ref: str) -> dict:
        profile = await self.profile(account)
        arrival = next((t for t in profile.transfers if t["ref"] == ref), None)
        if arrival is None:
            transfer = await self.city.transfer(ref)
            arrival = {**transfer, "dir": "IN", "other": transfer["from_account"]}
        usual = self.run.policies.usual(profile.bank, profile.type)
        payer = await self.profile(arrival["other"]) if arrival.get("other", "CASH") != "CASH" else None
        direct = ref in {t["ref"] for t in self.state["reported"]} or payer is not None and payer.account in {
            t["from_account"] for t in self.state["reported"]}
        phones = [p for p in (self.state.get("trace") or {}).get("places", []) if p["account"] != account]
        shared = [p["account"] for p in phones if profile.record.get("phone")
                  and (await self.city.account(p["account"])).get("phone") == profile.record["phone"]]
        signs = score.signs_of(profile, arrival, usual, self.run.linked_cases(account, self.id), shared)
        if direct:
            signs += filter(None, [score.claim_sign(self.claim.get("story", "UNCLEAR"))])
            signs += score.payer_signs(payer, arrival)
            if self.state["statements"] and self.claim.get("story") in ("UNAUTHORISED", "TRICKED"):
                signs.append({"name": "STATEMENT", "points": 1, "text": "The caller confirmed it in a formal statement"})
        else:
            signs.append({"name": "FROM_SUSPECT", "points": 2, "text": "The money came straight from an account already in this trace"})
        signs += await self.study_fee_signs(profile)
        signs += score.apply_corrections(signs, store.corrections_of(profile.bank), profile.type)
        return {**score.verdict(signs), "account": account, "type": profile.type, "ref": ref}

    async def _trace(self) -> Trace:
        trace = await follow(self.city, self.state["reported"], self._assess, self._held_at)
        before = {p["account"]: p for p in (self.state.get("trace") or {}).get("places", [])}
        self.state["trace"] = trace.as_dict()
        judged = self.state.setdefault("assessments", {})
        for place in trace.places.values():
            bank, verdict = bank_of(place.account), place.assessment
            old = before.get(place.account)
            if not old or old["left"] != place.left:
                self.step("TRACE", f"{place.account}: {place.received:,} Tk of the reported money arrived, {place.left:,} Tk should still be there",
                          {"arrivals": place.arrivals, "hop": place.hop}, bank)
            if judged.get(place.account, {}).get("score") != verdict["score"]:
                word = "suspicious" if verdict["freeze"] else "ordinary" if verdict["honest"] else "not sure yet"
                self.step("DECISION", f"{place.account} looks {word} (score {verdict['score']}, freeze from {score.FREEZE_AT})", verdict, bank)
                judged[place.account] = verdict
            if verdict["freeze"]:
                self._link(place.account)
            if score.only_amount(verdict):
                self.once(f"amount:{place.account}", "CHECK", f"{place.account} shows no thief-like behaviour, only an unusual payment and a report. "
                          "We hold just this amount; an honest seller can get it back with proof", bank=bank)
        if trace.cashed and trace.cashed != self.state.get("cashed"):
            self.state["cashed"] = trace.cashed
            self.step("TRACE", f"{trace.cashed:,} Tk has been taken out as cash")
        return trace

    def _link(self, account: str) -> None:
        """Optional task: connect victims whose money went to the same criminal account."""
        for other in self.run.linked_cases(account, self.id):
            links = self.state.setdefault("linked", {})
            if account not in links.setdefault(other, []):
                links[other].append(account)
                self.step("LINK", f"Stolen money of another victim also reached {account}", {"case": other}, bank_of(account))
                self.run.cases[other].linked_from(self.id, account)

    def linked_from(self, other: str, account: str) -> None:
        """The other side of a link, so both cases show it, also when this one is closed."""
        accounts = self.state.setdefault("linked", {}).setdefault(other, [])
        if account not in accounts:
            accounts.append(account)
            self.step("LINK", f"Stolen money of a later victim also reached {account}", {"case": other}, bank_of(account))
            self.save()

    def release_asked(self, other: Case) -> None:
        self.state.setdefault("release_requests", []).append(other.id)
        self.step("LINK", f"{other.customer['name']} asked to release money of this theft, case {other.city_id}", {"case": other.id})
        self.save()

    # ---- 4. freeze ----
    async def _protect(self, place: Place) -> None:
        account, bank = place.account, bank_of(place.account)
        entry = self.state.setdefault("places", {}).setdefault(account, {"since": self.run.now(), "tries": 0})
        await self.act(f"watch:{account}:{int(self.run.minutes_since(entry['since']) // 30)}",
                       {"type": "WATCH_ACCOUNT", "account_id": account, "minutes": 30}, f"{account}, to see at once if the money moves", bank)
        if not place.assessment["freeze"]:
            return
        need = place.left - self._held(account)
        if need <= 0 or entry["tries"] >= 5 or self._pending(account) or self.run.minutes_left() < 6:
            return
        record = await self.city.account(account)
        if record.get("balance") is not None:
            free = record["balance"] - sum(f["amount"] for f in record.get("freezes", []) if f["status"] in ("ACTIVE", "STARTING", "UNDER_REVIEW"))
            need = min(need, free)
            if need <= 0:
                return
        lanes = self.run.policies.banks[bank]["lanes"]
        if any(lane.get("one_request_per_account") for lane in lanes) and any(f["account"] == account for f in self.freezes()):
            self.unsure(f"{account}: the bank takes one request per account in a case, so {need:,} Tk more can't be frozen here")
            return
        have = self._evidence(account, need)
        plan = self.run.policies.plan_freeze(bank, need, set(have) - set(entry.get("lacking", [])), self.run.now()[11:16])
        if not plan.ready:
            await self._get(plan.missing, account, need, bank)
            return
        if plan.kind == "TEMPORARY":
            await self._get(["POLICE_REPORT"], account, need, bank)
        entry["tries"] += 1
        channel = plan.channel if not entry.get("flip") else (None if plan.channel else "NIGHT")
        self.step("RULE", f"{plan.basis} allows this freeze", {"rule": plan.source, "kind": plan.kind}, bank)
        for number, amount in enumerate(plan.amounts):
            body = {"type": "REQUEST_FREEZE", "account_id": account, "amount": amount, "basis": plan.basis,
                    "evidence": self._ids(have)} | ({"channel": channel} if channel else {})
            await self.act(f"freeze:{account}:{entry['tries']}:{number}", body, f"{amount:,} Tk in {account} at {bank_name(bank)}", bank)

    def _pending(self, account: str) -> bool:
        return any(e["body"]["type"] == "REQUEST_FREEZE" and e["body"]["account_id"] == account
                   and e["state"] in ("NEW", "RUNNING", "RETRY", "UNKNOWN") for e in self.state["actions"].values())

    def _held(self, account: str) -> int:
        return sum(f["amount"] for f in self.freezes() if f["account"] == account and f["status"] in ("ACTIVE", "UNDER_REVIEW"))

    def _held_at(self, account: str, moment: str) -> int:
        """Money under our freeze at that moment. It can't have been part of a later payment."""
        return sum(f["amount"] for f in self.freezes() if f["account"] == account
                   and f["status"] in ("ACTIVE", "UNDER_REVIEW") and f.get("first", f["since"]) <= moment)

    def _evidence(self, account: str, amount: int) -> dict[str, list[str]]:
        """What we can prove now, by the names the bank documents use."""
        place = next((p for p in self.state["trace"]["places"] if p["account"] == account), None)
        arrivals = [m["ref"] for m in self.state["trace"]["moves"] if m["target"] == account]
        found = {"TRACE": arrivals, "ACCOUNT_CHECK": [account], "STATEMENT": self.statement_ids(),
                 "POLICE_REPORT": [f["id"] for f in self.state["files"] if self._police_report_fits(f)],
                 "APPROVAL": [e["result"]["evidence_id"] for e in self.state["actions"].values()
                              if e["body"]["type"] == "ESCALATE" and (e.get("result") or {}).get("status") == "APPROVED"
                              and e["body"]["account_id"] == account and e["body"]["amount"] >= amount]}
        return {name: ids for name, ids in found.items() if ids and place}

    @staticmethod
    def _ids(have: dict[str, list[str]]) -> list[str]:
        return [i for ids in have.values() for i in ids]

    def _police_report_fits(self, file: dict) -> bool:
        """NB-M03 1.3: the amount and the transaction on the report must match the records."""
        if file["kind"] != "POLICE_REPORT":
            return False
        if not file["transactions"] and not file["amounts"]:
            if not file.get("again"):
                self.unsure(f"The police report {file['id']} could not be read, so we could not check it against the records")
            return False
        reported = self.state["reported"]
        amounts = {t["amount"] for t in reported} | {sum(t["amount"] for t in reported)}
        fits = (not file["transactions"] or bool({t["ref"] for t in reported} & set(file["transactions"]))) \
            and (not file["amounts"] or bool(amounts & set(file["amounts"])))
        if not fits:
            self.unsure(f"The police report {file['id']} doesn't match the payment in the records, so it isn't used")
        return fits

    async def _get(self, missing: list[str], account: str, amount: int, bank: str) -> None:
        if "POLICE_REPORT" in missing:
            await self.ask("POLICE_REPORT", "because this bank needs it for a larger amount")
        if "APPROVAL" in missing:
            await self.act(f"approval:{account}:{amount}", {"type": "ESCALATE", "account_id": account, "amount": amount,
                           "evidence": self._ids(self._evidence(account, amount))}, f"{amount:,} Tk is above what the desk may freeze alone", bank)
        if "STATEMENT" in missing:
            story = self.result("ask:HOW_IT_HAPPENED")
            if story and story["status"] != "AVAILABLE":      # any answer counts as a statement
                await self.ask("AMOUNT_AND_TIME", "because this bank needs a statement")

    async def on_done(self, name: str, entry: dict) -> None:
        await super().on_done(name, entry)
        body, result = entry["body"], entry["result"]
        if body["type"] == "REQUEST_FREEZE":
            self._freeze_answered(body, result, entry["bank"])
        elif body["type"] in ("CONFIRM_FREEZE", "RELEASE_FREEZE"):
            freeze = next(f for f in self.freezes() if f["id"] == body["freeze_id"])
            if result["status"] == "ACCEPTED":
                freeze |= {"status": "ACTIVE", "kind": "PERMANENT", "basis": body["basis"]} if body["type"] == "CONFIRM_FREEZE" else {"status": "RELEASED"}
            else:
                freeze["refusals"] = freeze.get("refusals", 0) + 1

    def _freeze_answered(self, body: dict, result: dict, bank: str) -> None:
        place = self.state["places"][body["account_id"]]
        if result["status"] == "ACCEPTED":
            lane = self.run.policies.lane(bank, body["basis"]) or {}
            values = {"id": result["freeze_id"], "account": body["account_id"], "bank": bank, "amount": body["amount"],
                      "kind": result.get("kind", "PERMANENT"), "basis": body["basis"], "status": "ACTIVE",
                      "since": self.run.now(), "minutes": lane.get("seen_minutes") or lane.get("minutes")}
            old = next((f for f in self.freezes() if f["id"] == result["freeze_id"]), None)
            old.update(values) if old else self.freezes().append(values | {"first": self.run.now()})
            if self.run.policies.lane(bank, body["basis"]) is None:      # the rule changed while the bank was working
                new_basis = next((c["document"] for c in reversed(self.run.changes) if c["withdrawn"] == body["basis"] and c["lanes"]), None)
                (old or self.freezes()[-1]).update(status="UNDER_REVIEW", new_basis=new_basis or body["basis"])
            return
        reason = result.get("reason")
        if reason == "WRONG_CHANNEL":
            place["flip"] = not place.get("flip", False)
        elif reason == "POLICE_REPORT_REQUIRED":
            place.setdefault("lacking", []).append("POLICE_REPORT")
        elif reason in ("DUPLICATE_REQUEST", "OVER_LIMIT"):
            place["tries"] = 99
            self.unsure(f"{bank_name(bank)} refused another request for {body['account_id']}: {reason}")

    # ---- 5. keep the freezes ----
    async def _keep_freezes(self) -> None:
        """Confirm temporary freezes and freezes under review; renew while a paper is missing."""
        for freeze in self.freezes():
            temporary = freeze["kind"] == "TEMPORARY" and freeze["status"] == "ACTIVE"
            if not (temporary or freeze["status"] == "UNDER_REVIEW") or freeze.get("refusals", 0) >= 4:
                continue
            account, bank = freeze["account"], freeze["bank"]
            basis = freeze.get("new_basis") or freeze["basis"]
            have = self._evidence(account, freeze["amount"])
            missing = self.run.policies.confirm_missing(bank, basis, freeze["amount"], set(have))
            if missing:
                await self._get(missing, account, freeze["amount"], bank)
            if missing == []:
                await self.act(f"confirm:{freeze['id']}:{basis}:{freeze.get('refusals', 0)}",
                               {"type": "CONFIRM_FREEZE", "freeze_id": freeze["id"], "basis": basis, "evidence": self._ids(have)},
                               f"{freeze['amount']:,} Tk in {account} under {basis}", bank)
            elif temporary and self.run.minutes_since(freeze["since"]) >= (freeze.get("minutes") or 20) / 2 and not self._pending(account):
                renewals = freeze["renewals"] = freeze.get("renewals", 0) + 1
                await self.act(f"renew:{freeze['id']}:{renewals}", {"type": "REQUEST_FREEZE", "account_id": account, "amount": freeze["amount"],
                               "basis": basis, "evidence": self._ids(have)}, f"renew the temporary freeze on {account}; the police report isn't here yet", bank)

    def rule_changed(self, change: dict, under_review: list[str]) -> None:
        for freeze in self.freezes():
            if freeze["id"] in under_review:
                freeze |= {"status": "UNDER_REVIEW", "new_basis": change["document"], "refusals": 0}
                self.step("RULE", f"The rule behind {freeze['id']} changed. It must be confirmed under {change['document']}",
                          {"needs": [lane["needs"] for lane in change["lanes"]]}, freeze["bank"])
        self.save()
        self.wake()

    def freeze_lapsed(self, event: dict) -> None:
        for freeze in self.freezes():
            if freeze["id"] == event["freeze_id"]:
                freeze["status"] = "LAPSED"
                lasted = round(self.run.minutes_since(freeze["since"]))
                lane = self.run.policies.lane(freeze["bank"], freeze["basis"])
                if lane and lasted < lane.get("seen_minutes", lane.get("minutes", 0)):
                    lane["seen_minutes"] = max(lasted, 8)      # the API's behaviour counts, not the document
                self.step("RESULT", f"The temporary freeze on {freeze['account']} ended without being confirmed", event, freeze["bank"], failed=True)
        self.save()
        self.wake()

    def run_ended(self) -> None:
        """A freeze that is still temporary or under review when the run ends doesn't count, so we don't show it as held."""
        for freeze in self.freezes():
            if freeze["status"] == "UNDER_REVIEW" or (freeze["status"] == "ACTIVE" and freeze["kind"] == "TEMPORARY"):
                freeze["status"] = "LAPSED"
                self.step("RESULT", f"The freeze on {freeze['account']} was never confirmed and ended with the run", bank=freeze["bank"], failed=True)
        self.save()

    # ---- 6. close ----
    def age(self) -> float:
        return self.run.minutes_since(self.message["at"])

    def _near_end(self) -> bool:
        return self.run.minutes_left() <= CLOSE_BEFORE_END

    async def _finish(self, trace: Trace) -> None:
        suspicious = [p for p in trace.places.values() if p.assessment["freeze"]]
        doubtful = [p for p in trace.frontier if not p.assessment["freeze"]]
        open_money = [p for p in trace.frontier if p.assessment["freeze"] and p.left > self._held(p.account)
                      and self.state["places"][p.account]["tries"] < 5]
        story_known = self.result("ask:HOW_IT_HAPPENED") is not None or self.age() > 12
        settled = all(f["kind"] == "PERMANENT" and f["status"] != "UNDER_REVIEW" for f in self.freezes() if f["status"] in ("ACTIVE", "UNDER_REVIEW"))
        working = any(e["body"]["type"] in ("REQUEST_FREEZE", "CONFIRM_FREEZE", "ESCALATE", "RELEASE_FREEZE")
                      and e["state"] in ("NEW", "RUNNING", "RETRY", "UNKNOWN") for e in self.state["actions"].values())
        if await self._undo_if_quarrel():
            return
        if not self._near_end():
            if not story_known or open_money or not settled or working:
                return
            if doubtful and self.age() < PATIENCE:
                return
        if not suspicious:
            await self._close_without_theft(trace, doubtful)
        else:
            await self._close_with_result(trace)

    async def _undo_if_quarrel(self) -> bool:
        """The statement can show that our own freeze was wrong. Then we lift it ourselves."""
        if self.claim.get("story") != "QUARREL":
            return False
        active = [f for f in self.freezes() if f["status"] == "ACTIVE"]
        for freeze in active:
            await self.act(f"release:{freeze['id']}", {"type": "RELEASE_FREEZE", "freeze_id": freeze["id"],
                           "reason": "The caller's own statement describes a quarrel, not a theft", "evidence": self._ids(self._evidence(freeze["account"], 0))},
                           f"our freeze on {freeze['account']} was wrong", freeze["bank"])
        return bool(active) and not self._near_end()

    async def _close_without_theft(self, trace: Trace, doubtful: list[Place]) -> None:
        signs = [s for p in trace.places.values() for s in p.assessment["signs"]]
        for place in doubtful:
            self.unsure(f"{place.account}: the signs were too weak to freeze somebody's money (score {place.assessment['score']})")
        refs = ", ".join(t["ref"] for t in self.state["reported"])
        name = "third_party" if self.state.get("third_party") else "not_theft"
        facts = "; ".join(s["text"] for s in signs)
        await self.close("REJECTED", texts.to_caller(name, self.language, refs=refs, why=texts.why(signs, self.language)),
                         f"No freeze for {refs}. What we weighed: {facts}.",
                         [t["ref"] for t in self.state["reported"]] + list(trace.places) + self.statement_ids())

    async def _close_with_result(self, trace: Trace) -> None:
        frozen = sum(f["amount"] for f in self.freezes() if f["status"] == "ACTIVE" and f["kind"] == "PERMANENT")
        stolen = trace.stolen
        outcome = "RECOVERED" if frozen >= stolen else "PARTIAL" if frozen else "LOST"
        refs = ", ".join(t["ref"] for t in self.state["reported"])
        if self.state.get("third_party"):
            caller = texts.to_caller("third_party", self.language)
        else:
            caller = texts.to_caller(outcome.lower(), self.language, frozen=frozen, stolen=stolen, lost=max(0, stolen - frozen), refs=refs)
        path = "; ".join(f"{m['ref']} {m['amount']:,} Tk {m['source']} to {m['target']}" for m in trace.moves)
        held = "; ".join(f"{f['id']} {f['amount']:,} Tk in {f['account']} ({f['kind'].lower()}, {f['status'].lower()}, basis {f['basis']})" for f in self.freezes()) or "none"
        unsure = " Not certain: " + "; ".join(self.state["unsure"]) + "." if self.state["unsure"] else ""
        evidence = [m["ref"] for m in trace.moves if m["target"] != "CASH"] + list(trace.places) + self.statement_ids()
        evidence += [f["id"] for f in self.state["files"]]
        await self.close(outcome, caller, f"Stolen {stolen:,} Tk, frozen {frozen:,} Tk, taken as cash {trace.cashed:,} Tk. "
                         f"Path: {path}. Freezes: {held}.{unsure}", evidence)
