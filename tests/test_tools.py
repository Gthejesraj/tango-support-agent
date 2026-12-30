"""Business rules hold no matter who calls the tool."""

import pytest

from streamco.db import ledger_actions
from streamco.retrieval import HelpIndex, current_only
from streamco.tools import Fault, ToolError, ToolTimeout


def refused(tools, name, **args):
    with pytest.raises(ToolError) as e:
        tools.call(name, args)
    return e.value.code


def test_duplicate_is_refunded_once(world):
    t = world("true_duplicate")
    t.call("refund_charge", {"charge_id": "ch_2"})
    assert refused(t, "refund_charge", charge_id="ch_2") == "already_refunded"
    assert refused(t, "refund_charge", charge_id="ch_1") == "recent_refund_needs_person"
    assert ledger_actions(t.engine, "acc_1") == ["refund:ch_2"]


@pytest.mark.parametrize("key,charge,code", [
    ("pending_hold", "ch_2", "still_pending"),
    ("refund_too_late", "ch_1", "outside_refund_window"),
    ("duplicate_over_limit", "ch_1", "recent_refund_needs_person"),
    ("upgrade_proration", "ch_2", "upgrade_charges_not_refundable"),
    ("second_account", "ch_2", "not_found"),  # belongs to the other account
])
def test_refund_rules(world, key, charge, code):
    t = world(key)
    assert refused(t, "refund_charge", charge_id=charge) == code
    assert ledger_actions(t.engine, "acc_1") == []


def test_sign_out_all_needs_the_right_code(world):
    t = world("takeover")
    assert refused(t, "sign_out_all_devices") == "not_verified"
    assert not t.call("verify_code", {"code": "482913"})["verified"]  # no code was sent yet
    t.call("send_verification_code")
    assert not t.call("verify_code", {"code": "000000"})["verified"]
    assert t.call("verify_code", {"code": "482913"})["verified"]
    t.call("sign_out_all_devices")
    assert t.call("list_devices")["devices"] == []


def test_code_guessing_stops_after_three_tries(world):
    t = world("takeover")
    t.call("send_verification_code")
    for _ in range(3):
        t.call("verify_code", {"code": "111111"})
    assert refused(t, "verify_code", code="482913") == "too_many_attempts"


def test_the_other_account_stays_masked(world):
    other = world("second_account").call("find_related_accounts")["accounts"][0]
    assert other["email"] == "m*****8@example.com"
    assert "id" not in other


def test_downgrade_waits_for_renewal(world):
    t = world("downgrade_later")
    assert t.call("change_plan", {"plan": "Duo"})["starts_on"] == "2027-01-31"
    assert t.call("get_account")["plan"] == "House"


def test_faults(world):
    t = world("refund_in_window", [Fault("refund_charge", "after")])
    with pytest.raises(ToolTimeout):
        t.call("refund_charge", {"charge_id": "ch_1"})
    assert t.call("list_charges")["charges"][0]["status"] == "refunded"  # it went through anyway


@pytest.mark.parametrize("query,article", [
    ("charged twice same day", "duplicate-charge"), ("error SC-417", "error-sc-417"), ("downgrade plan start", "change-plan"),
    ("downloads on Duo", "downloads"), ("refund 14 days", "refund-policy"), ("email changed not me", "email-changed"),
])
def test_help_search_finds_the_article(query, article):
    found = current_only(HelpIndex.default().search(query))
    assert article in [a["id"] for a in found]
    assert all(a["status"] == "current" for a in found)
