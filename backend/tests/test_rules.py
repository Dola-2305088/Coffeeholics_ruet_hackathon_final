from app.rules.change import build_change, read_with_patterns
from app.rules.policy import BASE, Policies

P = Policies()


def test_neon_small_amount_is_permanent_on_a_trace():
    plan = P.plan_freeze("NEON", 25000, {"TRACE"}, "23:00")
    assert (plan.basis, plan.kind, plan.ready) == ("NB-M03", "PERMANENT", True)


def test_neon_large_amount_uses_a_temporary_freeze_until_the_police_report():
    plan = P.plan_freeze("NEON", 50000, {"TRACE", "STATEMENT"}, "23:00")
    assert (plan.basis, plan.kind, plan.ready) == ("NB-C14", "TEMPORARY", True)
    plan = P.plan_freeze("NEON", 50000, {"TRACE", "STATEMENT", "POLICE_REPORT"}, "23:00")
    assert (plan.basis, plan.kind) == ("NB-M03", "PERMANENT")


def test_byte_city_bank_needs_approval_above_100000_and_never_splits():
    assert P.plan_freeze("BCB", 100000, {"TRACE"}, "23:00").ready
    plan = P.plan_freeze("BCB", 130000, {"TRACE"}, "23:00")
    assert plan.missing == ["APPROVAL"] and plan.amounts == [130000]


def test_doel_splits_into_requests_of_50000():
    assert P.plan_freeze("DOEL", 120000, {"TRACE"}, "23:00").amounts == [50000, 50000, 20000]


def test_old_harbour_night_channel_starts_at_2330():
    have = {"TRACE", "ACCOUNT_CHECK"}
    assert P.plan_freeze("OHB", 1, have, "23:29").channel is None
    assert P.plan_freeze("OHB", 1, have, "23:30").channel == "NIGHT"
    assert P.plan_freeze("OHB", 1, have, "05:59").channel == "NIGHT"
    assert P.plan_freeze("OHB", 1, have, "06:00").channel is None


def _change(bank, withdrawn, body):
    event = {"bank": bank, "withdrawn": withdrawn, "document": {"id": "NEW-1", "title": "New rule"}}
    policies = Policies([build_change(event, BASE[bank]["lanes"], body)])
    return policies


def test_bangla_change_adds_the_statement_and_keeps_the_limit():
    p = _change("DOEL", "DW-C11", "১. প্রতিটি অনুরোধে এখন **trace** এবং **অভিযোগকারীর বক্তব্য** লাগবে।\n২. এক অনুরোধে সর্বোচ্চ **40,000 Tk**।")
    plan = p.plan_freeze("DOEL", 50000, {"TRACE"}, "23:50")
    assert plan.basis == "NEW-1" and plan.missing == ["STATEMENT"] and plan.amounts == [40000, 10000]


def test_english_change_moves_the_approval_limit():
    p = _change("BCB", "BC-M04", "A freeze needs a trace. Above 60,000 Tk, it needs an approval from the duty manager.")
    assert p.plan_freeze("BCB", 60000, {"TRACE"}, "23:50").ready
    assert p.plan_freeze("BCB", 60001, {"TRACE"}, "23:50").missing == ["APPROVAL"]


def test_evidence_no_longer_needed_is_dropped():
    assert "STATEMENT" in read_with_patterns("The statement is no longer needed.")["dropped"]


def test_a_change_that_is_not_about_freezing_opens_no_new_way_to_freeze():
    p = _change("DOEL", "DW-M02", "To release money, a statement is needed.")
    assert [lane["basis"] for lane in p.banks["DOEL"]["lanes"]] == ["DW-C11"]
