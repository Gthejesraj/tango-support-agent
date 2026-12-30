"""The designed agent end to end, plus a hostile model to prove the code rules hold on their own."""

import pytest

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
    assert "someone is in my account" in packet["summary"] and "Lisbon" in packet["summary"]
    assert packet["priority"] == "urgent" and "sign_out_all_devices: done" in packet["tried"]


def test_handoff_mentions_what_was_already_done(chat):
    turns, _ = chat("true_duplicate", ["charged twice", "yes", "let me talk to a person"])
    packet = next(t["args"] for t in turns[-1].trace["tools"] if t["tool"] == "create_handoff")
    assert packet["tried"] == "Done earlier: refund_charge. Read the account."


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
