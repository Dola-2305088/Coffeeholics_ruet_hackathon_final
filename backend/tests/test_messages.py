import pytest

from app.llm.understand import read_amount, read_with_words
from app.store import mask


@pytest.mark.parametrize("text, intent", [
    ("আমার অ্যাকাউন্ট থেকে ৫০,০০০ টাকা চুরি হয়ে গেছে", "THEFT"), ("Somebody stole 5,000 Tk from me", "THEFT"),
    ("amar taka atke ache, chere din", "RELEASE"), ("wallet theke taka tulte parchi na", "RELEASE"),
    ("amar balance koto?", "ACCOUNT_INFO"), ("When does the branch open?", "QUESTION"), ("Dhonnobad", "NOTHING")])
def test_intents_without_an_llm(text, intent):
    assert read_with_words(text)["intent"] == intent


def test_a_fake_parcel_link_is_not_a_quarrel():
    assert read_with_words("parcel er ekta link ashchilo, chap dewar por taka nai")["story"] == "TRICKED"
    assert read_with_words("seller product dey nai, refund chai")["story"] == "QUARREL"


@pytest.mark.parametrize("text, amount", [("85 hajar taka", 85000), ("1,30,000 taka", 130000), ("২ লাখ টাকা", 200000), ("TX-123456", None)])
def test_amounts(text, amount):
    assert read_amount(text) == amount


def test_phone_numbers_never_reach_the_records():
    for number in ("01711-234567", "01711234567", "+8801711234567", "01XXX-110234"):
        assert "234567" not in mask(f"call {number} now") and "110234" not in mask(f"call {number} now")
    assert mask({"phone": "01XXX-110234"}) == {"phone": "[phone hidden]"}
    assert mask("TX-7043816 in BC-1029, 85000 Tk") == "TX-7043816 in BC-1029, 85000 Tk"
