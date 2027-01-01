"""A request to unfreeze money. Owning the account is not enough: the money's source must check out."""
from .. import store
from ..fraud import score
from ..fraud.profile import Profile, hours_between
from ..llm.understand import read_with_words, understand
from ..rules.policy import bank_of
from . import texts
from .case import Case


class Release(Case):
    KIND = "RELEASE"

    async def tick(self) -> None:
        if self.finished:
            return
        await self.open_in_city()
        if not self.state.get("freeze") and not await self._find_freeze():
            return
        answer = await self.ask("SOURCE_OF_MONEY", "to compare it with the records")
        waited = self.run.minutes_since(self.message["at"])
        if answer is None and self.run.minutes_left() > 5:
            return
        if answer and answer["status"] == "LATER" and not self.statement_ids() and waited < 25 and self.run.minutes_left() > 5:
            return
        if "verdict" not in self.state:
            await self._judge()
        await self._carry_out()

    # ---- which freeze ----
    async def _find_freeze(self) -> bool:
        named = [a for a in self.claim.get("accounts", []) if a not in self.customer["accounts"]]
        if named or self.claim.get("about") == "OTHER":
            return await self._refuse_stranger(named)
        found = []
        for account in self.customer["accounts"]:
            record = await self.city.account(account)
            freezes = record.get("freezes", record.get("own_freezes", []))
            found += [f for f in freezes if f["status"] in ("ACTIVE", "UNDER_REVIEW")]
            self.step("CHECK", f"{account}: {len(freezes)} freeze(s) on record", freezes, bank_of(account))
        if not found:
            await self.close("REJECTED", texts.to_caller("no_freeze", self.language),
                             "The caller asked for a release, but no account of theirs has a freeze.", list(self.customer["accounts"]))
            return False
        claimed = self.claim.get("amount")
        chosen = min(found, key=lambda f: abs(f["amount"] - claimed) if claimed else -f["amount"])
        payment = await self._frozen_payment(chosen)
        self.state["freeze"], self.state["payment"] = chosen, payment
        store.save_case(self.id, title=f"Release {chosen['amount']:,} Tk in {chosen['account_id']}")
        return True

    async def _refuse_stranger(self, named: list[str]) -> bool:
        self.step("DECISION", "The caller is not the owner, and a release needs a full check (City Notice 2, section 3)", {"accounts": named})
        await self.close("RELEASE_REFUSED", texts.to_caller("privacy", self.language),
                         "Somebody who doesn't own the account asked for a release. Nothing was shared and the freeze stays.", [])
        return False

    async def _frozen_payment(self, freeze: dict) -> dict | None:
        """The payment behind the freeze: same amount, else the smallest one that covers it."""
        arrivals = (await self.profile(freeze["account_id"])).before(self.run.now())
        exact = [t for t in arrivals if t["amount"] == freeze["amount"]]
        covering = sorted((t for t in arrivals[-15:] if t["amount"] > freeze["amount"]), key=lambda t: t["amount"])
        payment = (exact[-1:] or covering[:1] or [None])[0]
        if payment:
            self.step("CHECK", f"The frozen money came with {payment['ref']}, {payment['amount']:,} Tk on {payment['at'][:10]}", payment, bank_of(freeze["account_id"]))
        else:
            self.unsure("No payment in the records explains the frozen amount")
        return payment

    # ---- is the explanation true ----
    async def _judge(self) -> None:
        freeze, payment = self.state["freeze"], self.state["payment"]
        profile = await self.profile(freeze["account_id"])
        signs = [] if payment is None else self._signs(profile, payment, await self._claimed_source())
        if payment and payment.get("other", "CASH") != "CASH":
            signs += await self._sender_signs(payment)
        if fee := await self.study_fee_signs(profile):
            signs.append({"name": "STUDY_FEE", "points": 3, "text": fee[0]["text"]})
        if payment and (source := self.run.stolen_in(payment["ref"])):
            signs.append({"name": "STOLEN_MONEY", "points": -6, "text": f"{payment['ref']} carried stolen money in case {source.city_id}"})
            self.step("LINK", f"The frozen money belongs to case {source.city_id}", {"case": source.id})
            self.state["money_of"] = source.id
            source.release_asked(self)
            if score.only_amount(source.state["assessments"].get(profile.account, {"freeze": False})):
                self.unsure("This is one person's word against the other's: a report says stolen, and the owner's account shows no thief-like "
                            "behaviour. The freeze stays, and a bank officer should look at proof of a sale or work")
        signs += self._corrected(signs, profile)
        total = sum(s["points"] for s in signs)
        if freeze["account_id"] not in self.customer["accounts"]:
            total = -9
        release = payment is not None and total >= 3
        self.state["verdict"] = {"release": release, "score": total, "signs": signs, "account": profile.account, "type": profile.type}
        if 0 < total < 3:
            self.unsure("Some records support the owner, but not enough to be sure, so the freeze stays")
        self.step("DECISION", f"{'Release' if release else 'Keep'} the freeze (score {total}, release from 3)", self.state["verdict"], profile.bank)

    @staticmethod
    def _corrected(signs: list[dict], profile: Profile) -> list[dict]:
        """Corrections count suspicion. Here points speak for the owner, so their direction is turned around."""
        found = score.apply_corrections(signs, store.corrections_of(profile.bank), profile.type)
        return [sign | {"points": -sign["points"]} for sign in found]

    async def _claimed_source(self) -> str | None:
        """What the owner says the money is. The later statement counts over the first message."""
        for statement in reversed(self.state["statements"]):
            read = await understand(self.llm, statement["text"], self.id)
            source = read["source"] or read_with_words(statement["text"])["source"]
            if source:
                return source
        return self.claim.get("source")

    @staticmethod
    def _signs(p: Profile, payment: dict, source: str | None) -> list[dict]:
        def sign(name, points, text):
            return {"name": name, "points": points, "text": text}
        sender = payment.get("other")
        earlier = [t for t in p.dealings_with(sender, payment["at"]) if t["dir"] == "IN"]
        alike = [t for t in earlier if hours_between(t["at"], payment["at"]) > 24 and 0.5 * payment["amount"] <= t["amount"] <= 2 * payment["amount"]]
        signs = []
        if len(alike) >= 2:
            signs.append(sign("REGULAR_PAYER", 3, f"{sender} paid this account {len(alike)} times before with similar amounts"))
        elif earlier:
            signs.append(sign("KNOWN_SENDER", 1, f"{sender} paid this account before, but not regularly with such amounts"))
        else:
            signs.append(sign("NEW_SENDER", -2, f"{sender} never paid this account before"))
        if p.type in ("BUSINESS", "AGENT") and p.usual_month and payment["amount"] <= 0.6 * p.usual_month and p.age_days > 180:
            signs.append(sign("FITS_BUSINESS", 3, f"Ordinary for this {p.type.lower()}: it receives about {p.usual_month:,.0f} Tk a month"))
        if source in ("SALARY", "TUITION", "RENT"):
            word = {"SALARY": "salary", "TUITION": "tuition", "RENT": "rent"}[source]
            usual_sender = {t["other"] for t in p.before(payment["at"]) if word in (t.get("memo") or "").lower()}
            if usual_sender and sender not in usual_sender:
                signs.append(sign("STORY_DIFFERS", -3, f"The owner says it is {word}, but earlier {word} came from {', '.join(sorted(usual_sender))}"))
            elif len(alike) >= 2:
                signs.append(sign("STORY_FITS", 1, f"The owner says it is {word}, and the regular payments support that"))
            else:
                signs.append(sign("STORY_UNSUPPORTED", -1, f"The owner says it is {word}, but this payer has no such history"))
        if p.record.get("sim_changed"):
            signs.append(sign("SIM_CHANGED", -1, "The SIM on the account was changed recently (weak on its own)"))
        return signs

    async def _sender_signs(self, payment: dict) -> list[dict]:
        """If the sender had just received the money from a stranger, this may be stolen money passing through."""
        sender = await self.profile(payment["other"])
        if sender.limited:
            return []
        arrivals = [t for t in sender.before(payment["at"]) if t["amount"] >= 0.8 * payment["amount"]
                    and sender.dealt_before(t) is False and t["at"][:10] >= payment["at"][:10]]
        if not arrivals:
            return []
        source = arrivals[-1]
        return [{"name": "PASSED_THROUGH", "points": -3,
                 "text": f"The sender had just received {source['amount']:,} Tk from a stranger ({source['ref']}) the same day"}]

    # ---- act ----
    async def _carry_out(self) -> None:
        freeze, payment, verdict = self.state["freeze"], self.state["payment"], self.state["verdict"]
        account, bank = freeze["account_id"], bank_of(freeze["account_id"])
        evidence = [account] + ([payment["ref"]] if payment else []) + self.statement_ids()
        facts = "; ".join(s["text"] for s in verdict["signs"]) or "the frozen payment could not be explained"
        needs, source = self.run.policies.release_needs(bank)
        if not verdict["release"]:
            self.step("RULE", "The freeze stays", {"rule": source}, bank)
            await self.close("RELEASE_REFUSED", texts.to_caller("refused", self.language, amount=freeze["amount"]),
                             f"{freeze['freeze_id']} stays. What we weighed: {facts}.", evidence)
            return
        if "STATEMENT" in needs and not self.statement_ids():
            other = await self.ask("RECENT_ACTIVITY", "because this bank needs a statement")
            if other is None and self.run.minutes_left() > 4:
                return
        entry = await self.act(f"release:{freeze['freeze_id']}", {"type": "RELEASE_FREEZE", "freeze_id": freeze["freeze_id"],
                               "reason": facts[:400], "evidence": evidence}, f"{freeze['amount']:,} Tk in {account}", bank)
        if entry.get("result"):
            if entry["result"]["status"] == "ACCEPTED":
                await self.close("RELEASED", texts.to_caller("released", self.language, amount=freeze["amount"]),
                                 f"{freeze['freeze_id']} was lifted. What we weighed: {facts}. Rule: {source}", evidence)
            else:
                self.unsure(f"We would release this, but the bank refused: {entry['result'].get('reason')}")
                await self.close("RELEASE_REFUSED", texts.to_caller("refused", self.language, amount=freeze["amount"]),
                                 f"The bank refused the release ({entry['result'].get('reason')}). What we weighed: {facts}.", evidence)
