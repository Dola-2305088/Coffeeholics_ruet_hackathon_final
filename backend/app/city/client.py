"""One place that talks to the Byte City API: key, rate limit, retries, short cache."""
import asyncio
import time

import httpx

from ..config import settings


class CityError(Exception):
    def __init__(self, status: int, code: str, message: str = ""):
        super().__init__(f"{code}: {message}")
        self.status, self.code, self.message = status, code, message

    @property
    def unknown(self) -> bool:
        """The request may or may not have worked, so it must be checked before it is repeated."""
        lost_on_the_way = self.status >= 500 and self.code == "HTTP_ERROR"      # a proxy's error page, not the city's answer
        return self.code in ("BANK_TIMEOUT", "NO_ANSWER") or lost_on_the_way

    @property
    def temporary(self) -> bool:
        return self.unknown or self.status in (429, 500, 503)


class CityClient:
    REQUESTS_PER_SECOND = 9        # the city allows 10

    def __init__(self, run_id: str | None = None, url: str | None = None, key: str | None = None):
        self.run = f"/v1/runs/{run_id}"
        self._http = httpx.AsyncClient(base_url=url or settings.city_url, timeout=12, trust_env=False,
                                       headers={"Authorization": f"Bearer {key or settings.city_key}"})
        self._next_slot = 0.0
        self._cache: dict[str, tuple[float, dict]] = {}

    async def close(self) -> None:
        await self._http.aclose()

    async def _slot(self) -> None:
        now = time.monotonic()
        slot = max(now, self._next_slot)
        self._next_slot = slot + 1 / self.REQUESTS_PER_SECOND
        await asyncio.sleep(slot - now)

    async def _send(self, method: str, path: str, body=None, headers=None) -> httpx.Response:
        for attempt in range(6):
            await self._slot()
            try:
                answer = await self._http.request(method, path, json=body, headers=headers)
            except httpx.HTTPError as problem:
                if method == "GET" and attempt < 3:
                    await asyncio.sleep(0.3 * 2 ** attempt)
                    continue
                raise CityError(0, "NO_ANSWER", type(problem).__name__) from problem
            if answer.status_code < 400:
                return answer
            try:
                error = answer.json()
            except ValueError:
                error = {}
            failure = CityError(answer.status_code, error.get("error", "HTTP_ERROR"), error.get("message") or f"no proper answer, status {answer.status_code}")
            # A refused-for-speed request did not happen, so it is always safe to send again.
            # A lookup changes nothing, so it can be repeated after any temporary failure.
            again = failure.status == 429 or (method == "GET" and failure.temporary and attempt < 3)
            if not again:
                raise failure
            await asyncio.sleep(0.3 * 2 ** attempt)
        raise CityError(429, "SLOW_DOWN", "Still too fast after several tries")

    async def get(self, path: str, fresh_for: float = 0) -> dict:
        kept = self._cache.get(path)
        if kept and time.monotonic() - kept[0] < fresh_for:
            return kept[1]
        data = (await self._send("GET", path)).json()
        self._cache[path] = (time.monotonic(), data)
        return data

    async def post(self, path: str, body: dict, key: str | None = None) -> dict:
        return (await self._send("POST", path, body, {"Idempotency-Key": key} if key else None)).json()

    # ---- lookups ----
    async def account(self, account: str) -> dict:
        return await self.get(f"{self.run}/accounts/{account}", fresh_for=3)

    async def transfers(self, account: str) -> list[dict]:
        """Oldest first."""
        data = await self.get(f"{self.run}/accounts/{account}/transfers", fresh_for=3)
        return sorted(data["transfers"], key=lambda t: t["at"])

    async def transfer(self, ref: str) -> dict:
        return await self.get(f"{self.run}/transfers/{ref}", fresh_for=3600)

    async def status(self) -> dict:
        return await self.get(self.run)

    async def inbox(self, after: int) -> list[dict]:
        data = await self.get(f"{self.run}/inbox?after={after}")
        return data if isinstance(data, list) else data.get("events", [])

    async def check(self) -> str:
        """One easy request that proves the address and the key. Returns "connected" or what is wrong."""
        try:
            await self._send("GET", "/v1/documents")
            return "connected"
        except CityError as problem:
            return str(problem)

    async def file(self, url: str) -> bytes:
        return (await self._send("GET", url)).content

    # ---- changes ----
    async def connect_bank(self, bank: str, token: str) -> None:
        await self.post(f"{self.run}/banks/{bank}/connect", {"token": token})

    async def reply(self, message: str, text: str) -> None:
        await self.post(f"{self.run}/messages/{message}/reply", {"message": text})

    async def open_case(self, message: str) -> str:
        return (await self.post(f"{self.run}/cases", {"message_ids": [message]}))["case_id"]

    async def add_message(self, case: str, message: str) -> None:
        await self.post(f"{self.run}/cases/{case}/messages", {"message_id": message})

    async def act(self, case: str, body: dict, key: str) -> dict:
        return await self.post(f"{self.run}/cases/{case}/actions", body, key)

    async def action(self, action: str) -> dict:
        return await self.get(f"{self.run}/actions/{action}")

    async def freeze(self, freeze: str) -> dict:
        return await self.get(f"{self.run}/freezes/{freeze}")

    async def close_case(self, case: str, outcome: str, caller: str, bank: str, evidence: list[str]) -> None:
        await self.post(f"{self.run}/cases/{case}/close", {
            "outcome": outcome, "message_to_caller": caller, "report_to_bank": bank, "evidence": evidence})
