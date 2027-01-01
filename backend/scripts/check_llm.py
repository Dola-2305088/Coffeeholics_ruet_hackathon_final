"""Try every LLM model and every way to read a scan, once, and say what works.   python -m scripts.check_llm"""
import asyncio
import io
import sys

import httpx
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select

from app import db, store
from app.config import settings
from app.llm import files
from app.llm.client import LLM
from app.llm.understand import SYSTEM

sys.stdout.reconfigure(encoding="utf-8")


def scanned_page() -> bytes:
    """An invented receipt, stored as a picture inside a PDF, as a scanner does."""
    page = Image.new("L", (1000, 1300), 245)
    pen = ImageDraw.Draw(page)
    pen.multiline_text((90, 120), "RECEIPT\n\nTransaction  TX-1234567\n\nAmount  Tk 12,500\n\nTime  22:41", fill=40, font=ImageFont.load_default(44), spacing=18)
    pdf = io.BytesIO()
    page.rotate(0.6, fillcolor=245).save(pdf, "PDF", resolution=150)
    return pdf.getvalue()


def verdict(good: bool, answer) -> str:
    return "works" if good else f"PROBLEM, answer: {answer}"


async def check_messages(llm: LLM) -> None:
    for model in (m for m in llm.models if m.reads_text):
        answer = await LLM([model]).ask("check", SYSTEM, "Message:\n<<<আমার অ্যাকাউন্ট থেকে ৫ হাজার টাকা চুরি হয়েছে>>>")
        good = bool(answer) and answer.get("intent") == "THEFT" and answer.get("amount") == 5000
        print(f"Message, {model.name}: {verdict(good, answer)}")


async def check_scans(llm: LLM) -> None:
    scan, find = scanned_page(), files.find_tesseract
    print("Scan, Tesseract on this machine:", end=" ")
    if find():
        found = await files.read_file(LLM([]), scan, None)
        print(verdict(found["transactions"] == ["TX-1234567"] and 12500 in found["amounts"], found))
    else:
        print("NOT FOUND, so scans depend on the models below")
    files.find_tesseract = lambda: None                        # now without it, to test each vision model
    for model in (m for m in llm.models if m.sees_images):
        found = await files.read_file(LLM([model]), scan, None)
        print(f"Scan, {model.name}: {verdict(found['transactions'] == ['TX-1234567'] and 12500 in found['amounts'], found['reader'])}")
    files.find_tesseract = find


def list_models() -> None:
    for name, url, key in (("Groq", settings.groq_url, settings.groq_key), ("Gemini", settings.gemini_url, settings.gemini_key)):
        if key:
            listing = httpx.get(url.replace("/chat/completions", "/models"), headers={"Authorization": f"Bearer {key}"}, timeout=20)
            names = [m["id"].removeprefix("models/") for m in listing.json().get("data", [])] if listing.status_code == 200 else f"HTTP {listing.status_code}"
            print(f"{name} models: {names}")


async def main() -> None:
    db.create_tables()
    llm = LLM()
    if not llm.models:
        print("No key is set. Set GROQ_API_KEY and GEMINI_API_KEY first.")
    await check_messages(llm)
    await check_scans(llm)
    for failure in last_failures():
        print("  why:", failure)
    list_models()


def last_failures() -> list[str]:
    return [r["message"] for r in store.rows(select(db.failures).where(db.failures.c.source == "LLM").order_by(db.failures.c.id.desc()).limit(5))]


if __name__ == "__main__":
    asyncio.run(main())
