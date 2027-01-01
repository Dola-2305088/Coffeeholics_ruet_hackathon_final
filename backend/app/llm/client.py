"""Calls an LLM and always returns JSON or None.

Groq and Gemini both speak the OpenAI chat format, so one small client covers them. Models are tried
in order; one that hits its limit rests for a while. None means "no LLM now": every caller has a
plain-code answer for that, so a run never stops because a model is down.
"""
import asyncio
import base64
import json
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from .. import store
from ..config import settings

IMAGE_TIMEOUT = 30       # seconds; reading a scan takes a vision model longer than reading a message
PRICES = json.loads((Path(__file__).parent / "prices.json").read_text("utf-8"))


@dataclass
class Model:
    name: str
    url: str
    key: str
    sees_images: bool
    reads_text: bool = True
    resting_until: float = 0.0


def _models() -> list[Model]:
    groq = [Model(m, settings.groq_url, settings.groq_key, False) for m in settings.groq_models if settings.groq_key]
    seeing = [Model(m, settings.groq_url, settings.groq_key, True, False) for m in settings.groq_vision_models if settings.groq_key]
    gemini = [Model(m, settings.gemini_url, settings.gemini_key, True) for m in settings.gemini_models if settings.gemini_key]
    return groq + seeing + gemini          # each scan goes to the fast Groq model first, then to Gemini


def _rest(reply: httpx.Response) -> float:
    """Seconds to leave a model alone after an error. Its own advice counts, within reason."""
    try:
        return min(60.0, max(1.0, float(reply.headers.get("retry-after", ""))))
    except ValueError:
        return 30.0


class LLM:
    def __init__(self, models: list[Model] | None = None):
        self.models = _models() if models is None else models
        self._http = httpx.AsyncClient(timeout=settings.llm_timeout)
        self._turns = asyncio.Semaphore(3)

    async def ask(self, purpose: str, system: str, user: str, case_id: str | None = None,
                  images: list[bytes] = (), max_tokens: int = 700) -> dict | None:
        async with self._turns:
            for model in self.models:
                if time.monotonic() < model.resting_until or not (model.sees_images if images else model.reads_text):
                    continue
                answer = await self._try(model, purpose, system, user, case_id, images, max_tokens)
                if answer is not None:
                    return answer
        return None

    async def _try(self, model: Model, purpose, system, user, case_id, images, max_tokens) -> dict | None:
        started, used, error, answer = time.monotonic(), {}, None, None
        try:
            headers, body = {"Authorization": f"Bearer {model.key}"}, self._body(model, system, user, images, max_tokens)
            patience = IMAGE_TIMEOUT if images else settings.llm_timeout
            reply = await self._http.post(model.url, headers=headers, json=body, timeout=patience)
            if reply.status_code == 400:                      # some models refuse the optional settings
                plain = {k: v for k, v in body.items() if k not in ("reasoning_effort", "response_format")}
                reply = await self._http.post(model.url, headers=headers, json=plain, timeout=patience)
            if reply.status_code != 200:
                model.resting_until = time.monotonic() + _rest(reply)
                error = f"HTTP {reply.status_code}: {reply.text[:160]}"
            else:
                data = reply.json()
                used = data.get("usage") or {}
                text = data["choices"][0]["message"]["content"] or ""
                answer = json.loads(text[text.index("{"): text.rindex("}") + 1])
        except (httpx.HTTPError, ValueError, KeyError, IndexError) as problem:
            error = type(problem).__name__
            if isinstance(problem, httpx.HTTPError):            # no connection or too slow: let the next model answer first
                model.resting_until = time.monotonic() + 20
        if error:
            store.add_failure("LLM", f"{model.name}, {purpose}: {error}", case_id=case_id)
        self._record(model, purpose, case_id, used, error, started)
        return answer if isinstance(answer, dict) else None

    @staticmethod
    def _body(model: Model, system: str, user: str, images, max_tokens: int) -> dict:
        content = user if not images else [{"type": "text", "text": user}] + [
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(i).decode()}}
            for i in images]
        effort = "none" if model.name.startswith("qwen/") else "low"      # Qwen only knows none or default
        return {"model": model.name, "max_tokens": max_tokens + (2000 if images else 600), "temperature": 0,
                "reasoning_effort": effort, "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}]}

    @staticmethod
    def _record(model: Model, purpose: str, case_id, used: dict, error, started: float) -> None:
        price_in, price_out = PRICES.get(model.name, PRICES["default"])
        tokens_in, tokens_out = used.get("prompt_tokens", 0), used.get("completion_tokens", 0)
        store.add_llm_call(case_id=case_id, purpose=purpose, model=model.name, tokens_in=tokens_in,
                           tokens_out=tokens_out, cost=(tokens_in * price_in + tokens_out * price_out) / 1e6,
                           ok=error is None, ms=int((time.monotonic() - started) * 1000), error=error)
