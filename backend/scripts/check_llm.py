"""Try every configured model once, with Bangla text, and say what works.   python -m scripts.check_llm"""
import asyncio
import sys

import httpx

from app import db
from app.llm.client import LLM
from app.llm.understand import SYSTEM
from app.config import settings

sys.stdout.reconfigure(encoding="utf-8")


async def main() -> None:
    db.create_tables()
    llm = LLM()
    if not llm.models:
        print("No key is set. Set GROQ_API_KEY and GEMINI_API_KEY first.")
    for model in llm.models:
        answer = await LLM([model]).ask("check", SYSTEM, "Message:\n<<<আমার অ্যাকাউন্ট থেকে ৫ হাজার টাকা চুরি হয়েছে>>>")
        good = bool(answer) and answer.get("intent") == "THEFT" and answer.get("amount") == 5000
        print(f"{model.name}: {'works' if good else 'PROBLEM, answer: ' + str(answer)}")
    for name, url, key in (("Groq", settings.groq_url, settings.groq_key), ("Gemini", settings.gemini_url, settings.gemini_key)):
        if key:
            listing = httpx.get(url.replace("/chat/completions", "/models"), headers={"Authorization": f"Bearer {key}"}, timeout=20)
            names = [m["id"].removeprefix("models/") for m in listing.json().get("data", [])] if listing.status_code == 200 else f"HTTP {listing.status_code}"
            print(f"{name} models you can name in {name.upper()}_MODELS: {names}")


if __name__ == "__main__":
    asyncio.run(main())
