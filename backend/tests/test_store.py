import json

from app import db, store
from app.city.client import CityError

db.create_tables()


def test_events_are_stored_once_and_a_gap_is_noticed():
    uid = store.new_run("R-gap")
    assert [store.add_event(uid, {"n": n, "kind": "MESSAGE"}) for n in (1, 2, 4, 2)] == [True, True, True, False]
    assert store.events_complete_until(uid) == 2


def test_a_message_from_the_city_is_stored_without_its_phone_number():
    uid = store.new_run("R-phone")
    store.add_event(uid, {"n": 1, "kind": "MESSAGE", "customer": {"phone": "01711-223344"}, "text": "call 01711223344 or +8801711223344 or 01711-22-3344 or +880 1711 223344 or ০১৭১১২২৩৩৪৪"})
    stored = json.dumps(store.waiting_events(uid)[0]["payload"], ensure_ascii=False)
    assert "223344" not in stored and "22-3344" not in stored and "২২৩৩৪৪" not in stored


def test_a_proxy_error_is_repeated_but_a_clear_no_is_not():
    assert CityError(530, "HTTP_ERROR").temporary and CityError(502, "HTTP_ERROR").unknown
    assert CityError(504, "BANK_TIMEOUT").unknown and not CityError(503, "BANK_UNAVAILABLE").unknown
    assert not CityError(404, "RUN_NOT_FOUND").temporary
