import asyncio
import json

import httpx

from app import db
from app.llm.client import LLM, Model
from app.llm.understand import understand

db.create_tables()


def llm_with(answers):
    """answers: model name -> (status, content)"""
    seen = []

    def reply(request):
        name = json.loads(request.content)["model"]
        seen.append(name)
        status, content = answers[name]
        return httpx.Response(status, json={"choices": [{"message": {"content": content}}], "usage": {"prompt_tokens": 100, "completion_tokens": 50}})
    llm = LLM([Model(n, "https://llm.example/v1", "k", n == "eyes") for n in answers])
    llm._http = httpx.AsyncClient(transport=httpx.MockTransport(reply))
    return llm, seen


def test_a_model_at_its_limit_rests_and_the_next_one_answers():
    llm, seen = llm_with({"a": (429, ""), "b": (200, 'Sure: {"x": 1}')})
    assert asyncio.run(llm.ask("t", "s", "u")) == {"x": 1}
    asyncio.run(llm.ask("t", "s", "u"))
    assert seen == ["a", "b", "b"]


def test_scans_go_only_to_a_model_that_sees():
    llm, seen = llm_with({"a": (200, "{}"), "eyes": (200, '{"amount": 5}')})
    assert asyncio.run(llm.ask("t", "s", "u", images=[b"png"])) == {"amount": 5} and seen == ["eyes"]


def test_a_scan_gets_more_time_than_a_message():
    waits = []

    def reply(request):
        waits.append(request.extensions["timeout"]["read"])
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})
    llm = LLM([Model("eyes", "https://llm.example/v1", "k", True)])
    llm._http = httpx.AsyncClient(transport=httpx.MockTransport(reply))
    asyncio.run(llm.ask("t", "s", "u"))
    asyncio.run(llm.ask("t", "s", "u", images=[b"png"]))
    assert waits[1] > waits[0]


def test_without_any_llm_the_word_lists_answer():
    llm, _ = llm_with({"a": (500, "")})
    read = asyncio.run(understand(llm, "amar account theke 5 hajar taka churi hoise", "c"))
    assert (read["intent"], read["amount"], read["reader"]) == ("THEFT", 5000, "word lists")


def test_strange_llm_answers_do_not_get_through():
    llm, _ = llm_with({"a": (200, '{"intent": "FREEZE_EVERYTHING", "story": "x"}')})
    assert asyncio.run(understand(llm, "Dhonnobad", "c"))["reader"] == "word lists"


def test_a_vision_only_model_reads_no_messages():
    llm, seen = llm_with({"eyes": (200, '{"x": 1}')})
    llm.models[0].reads_text = False
    assert asyncio.run(llm.ask("t", "s", "u")) is None and seen == []
    assert asyncio.run(llm.ask("t", "s", "u", images=[b"jpeg"])) == {"x": 1}
