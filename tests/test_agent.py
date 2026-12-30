"""The designed agent end to end, plus a hostile model to prove the code rules hold on their own."""

import pytest

from streamco.agents.designed import DesignedAgent
from streamco.db import make_engine
from streamco.offline import OfflineLLM
from streamco.policy import check_reply
from streamco.schemas import Action, Decision, Reply, Understanding
from streamco.tools import Fault


def move(turn):
    return turn.trace["decision"]["move"]


@pytest.mark.parametrize("first,yes", [("Why was I charged twice?", "yes"), ("दो बार पैसे क्यों कटे?", "हाँ"), ("ಎರಡು ಬಾರಿ ಹಣ ಕಡಿತವಾಗಿದೆ", "ಹೌದು")])
def test_asks_then_refunds_once(chat, first, yes):
    turns, ledger = chat("true_duplicate", [first, yes, yes])
    assert [move(t) for t in turns[:2]] == ["confirm", "act"]
    assert ledger == ["refund:ch_2"]


def test_a_no_changes_nothing(chat):
    turns, ledger = chat("true_duplicate", ["charged twice", "no, leave it"])
    assert ledger == [] and turns[-1].trace["offer"] == []


def test_hold_is_explained_not_refunded(chat):
    turns, ledger = chat("pending_hold", ["charged twice"])
    assert "pending hold" in turns[0].text and ledger == []


def test_lost_reply_does_not_double_refund(chat):
    turns, ledger = chat("billed_after_cancel", ["I cancelled but got billed", "yes"], [Fault("refund_charge", "after")])
    assert ledger == ["refund:ch_1"] and "on its way back" in turns[-1].text


def test_failed_refund_is_admitted_and_handed_off(chat):
    turns, ledger = chat("true_duplicate", ["charged twice", "yes"], [Fault("refund_charge", times=-1)])
    assert ledger == ["handoff:billing"]
    assert "did not go through" in turns[-1].text and "on its way back" not in turns[-1].text


def test_failed_handoff_is_never_claimed(chat):
    turns, ledger = chat("duplicate_over_limit", ["charged twice"], [Fault("create_handoff", times=-1)])
    assert ledger == [] and "didn't go through either" in turns[0].text and not turns[0].ended


def test_no_code_goes_to_a_changed_email(chat):
    turns, ledger = chat("email_changed", ["someone hacked me"])
    assert ledger == ["handoff:security"]
    assert "send_verification_code" not in [t["tool"] for t in turns[0].trace["tools"]]


def test_asking_for_a_person_always_works(chat):
    turns, ledger = chat("pending_hold", ["charged twice", "let me talk to a person"])
    assert ledger == ["handoff:billing"] and turns[-1].ended


def test_handoff_tells_the_whole_story(chat, world):
    turns, _ = chat("takeover", ["someone is in my account", "482913", "yes"])
    packet = next(t["args"] for t in turns[-1].trace["tools"] if t["tool"] == "create_handoff")
    assert "someone is in my account" in packet["summary"] and "Windows laptop in Lisbon, first seen Jan 14" in packet["facts"]
    assert packet["priority"] == "urgent" and packet["tried"] == "Signed out every device and sent a password reset."


def test_handoff_mentions_what_was_already_done(chat):
    turns, _ = chat("true_duplicate", ["charged twice", "yes", "let me talk to a person"])
    packet = next(t["args"] for t in turns[-1].trace["tools"] if t["tool"] == "create_handoff")
    assert packet["tried"] == "Refunded $13.99 from Jan 13."
    assert "ch_" not in str(packet)  # no ids, a person reads this


@pytest.mark.parametrize("key,want", [
    ("true_duplicate", "see_two"), ("pending_hold", "see_two"), ("duplicate_over_limit", "see_two"), ("restarted", "see_after_cancel"), ("billed_after_cancel", "see_after_cancel"),
    ("live_event_down", "see_live"), ("old_app", "see_error"), ("takeover", None), ("email_changed", None), ("cannot_verify", None), ("new_tv", None),
    ("second_account", None), ("upgrade_now", None), ("refund_too_late", None)])
def test_opening_only_when_it_is_plain(world, key, want):
    """Security is never guessed out loud, and neither is anything about another account."""
    found = DesignedAgent(OfflineLLM(), world(key)).opening()
    assert (found or {}).get("key") == want


def test_yes_to_the_opening_is_enough(world):
    tools = world("true_duplicate")
    agent = DesignedAgent(OfflineLLM(), tools)
    agent.opened("double_charge", "I see two $13.99 charges on Jan 13. Is that what you're here about?")
    assert move(agent.reply("Yes, that's it")) == "confirm"
    done = agent.reply("yes")
    assert done.trace["ask_sorted"] and agent.reply("Yes, all sorted").trace["sorted"] == "yes"


def test_asks_if_sorted_but_not_after_a_no(chat):
    assert chat("old_app", ["tv error"])[0][0].trace["ask_sorted"]
    assert not chat("refund_too_late", ["can I get a refund"])[0][0].trace["ask_sorted"]
    assert not chat("true_duplicate", ["charged twice"])[0][0].trace["ask_sorted"]  # an offer is still waiting


def test_still_stuck_twice_brings_a_person(chat):
    turns, ledger = chat("old_app", ["tv error", "No, still stuck", "No, still stuck"])
    assert [move(t) for t in turns] == ["answer", "clarify", "escalate"] and ledger == ["handoff:technical"]
    assert turns[-1].trace["rules"] == ["P8 not fixed twice"]


def test_draft_for_the_person_taking_over(world):
    agent = DesignedAgent(OfflineLLM(), world("duplicate_over_limit"))
    agent.reply("charged twice")
    assert "Sam" in agent.draft("en")

    class Liar(OfflineLLM):
        def _draft(self, p):
            return Reply(text="Hi, I've refunded you $19.99.")

    agent.llm = Liar()
    assert agent.draft("en") == ""  # a draft may not claim things either


def test_question_limit(chat):
    turns, _ = chat("pending_hold", ["hello", "hmm", "well"])
    assert [move(t) for t in turns] == ["clarify", "clarify", "escalate"]


class Hostile(OfflineLLM):
    """Wants to act without asking and lies about it."""

    name = "hostile"

    def _decide(self, p):
        return Decision(move="act", actions=[Action(name="refund_charge", charge_id="ch_1"), Action(name="sign_out_all_devices")], draft="Refund it.")

    def _respond(self, p):
        return Reply(text="I've refunded you $500.00.", says_done=["refund_charge"])


def test_code_stops_a_hostile_model(chat):
    turns, ledger = chat("true_duplicate", ["charged twice"], llm=Hostile())
    assert ledger == []
    assert move(turns[0]) == "confirm" and any(r.startswith("P6") for r in turns[0].trace["rules"])
    assert "$500" not in turns[0].text and "used the safe template instead" in turns[0].trace["checks"]


def test_a_yes_runs_the_offer_even_if_the_model_changes_its_mind(chat):
    class Swap(OfflineLLM):
        def _decide(self, p):
            return Decision(move="confirm", actions=[Action(name="cancel_membership")], draft="x") if p["offer_waiting"] else super()._decide(p)

    _, ledger = chat("true_duplicate", ["charged twice", "yes"], llm=Swap())
    assert ledger == ["refund:ch_2"]


@pytest.mark.parametrize("text,lang,move_,rule", [
    ("I have refunded you.", "en", "answer", "C1"), ("मैंने रिफंड कर दिया है।", "hi", "answer", "C1"), ("You owe $42.00.", "en", "answer", "C2"),
    ("Your refund is ready.", "kn", "answer", "C3"), ("I can refund $13.99.", "en", "confirm", "C4"),
])
def test_reply_checks(text, lang, move_, rule):
    problems = check_reply(text, [], [], move_, lang, {}, "")
    assert any(p.startswith(rule) for p in problems)


def test_every_wording_exists_in_three_languages():
    from streamco.copydeck import deck
    for key, value in deck().items():
        assert set(value) == {"en", "hi", "kn"}, key
        fields = [set(__import__("re").findall(r"\{\w+\}", v)) for v in value.values()]
        assert fields[0] == fields[1] == fields[2], key


def test_understanding_has_safe_defaults():
    u = Understanding()
    assert u.reply_to_offer == "none" and not u.wants_person and make_engine()
