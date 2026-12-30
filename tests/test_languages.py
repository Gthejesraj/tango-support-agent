"""Any language in, any language out, and no number may change on the way."""

import pytest

from streamco.languages import in_language, resolve
from streamco.offline import OfflineLLM
from streamco.policy import amounts, check_reply
from streamco.schemas import Reply, Understanding
from streamco.translate import Translation, check_translation, translate


@pytest.mark.parametrize("text,guess,before,want", [
    ("¿Por qué me cobraron dos veces?", "es", "en", "es"), ("482913", "en", "ja", "ja"), ("ok", "es", "es", "es"),
    ("எனக்கு இரண்டு முறை", "hi", "en", "ta"),  # the letters overrule a wrong guess
    ("मला परतावा हवा आहे", "mr", "en", "mr"), ("refund kab milega", "hi", "en", "hi"), ("返金してください", "zh", "en", "ja"), ("我要退款", "zh-CN", "en", "zh"),
])
def test_language(text, guess, before, want):
    assert resolve(text, guess, before) == want


@pytest.mark.parametrize("text,lang,ok", [
    ("StreamCoで$13.99を返金しました。", "ja", True), ("Your refund is ready", "ja", False), ("Tu reembolso de 13,99 $ va en camino", "es", True),
    ("आपका रिफंड", "es", False), ("تم رد المبلغ", "ar", True), ("환불 $13.99 완료", "ko", True),
])
def test_right_letters(text, lang, ok):
    assert in_language(text, lang) is ok


@pytest.mark.parametrize("text,want", [("$13.99", [1399]), ("13,99 $", [1399]), ("१३.९९ $", [1399]), ("$500", [50000]), ("am 13.01. und 13.01.2027", []), ("app 6.2", [])])
def test_amounts(text, want):
    assert amounts(text) == want


@pytest.mark.parametrize("source,text,to,rule", [
    ("I refunded $13.99", "Te devolví 13,99 $", "es", None), ("I refunded $13.99", "Te devolví 19,99 $", "es", "T1"),
    ("Error SC-417 on Jan 13", "Fehler am 13. Januar", "de", "T1"), ("Two charges", "दो चार्ज, $20.00", "hi", "T2"),
    ("Write to m**a@example.com", "m**a@example.com पर लिखें", "hi", None), ("Hello there", "Hello there", "kn", "T3"), ("Jan 13", "१३ जनवरी", "hi", None),
])
def test_translation_checks(source, text, to, rule):
    problems = check_translation(source, text, to)
    assert (problems == []) if rule is None else any(p.startswith(rule) for p in problems)


def test_translation_retries_once_then_warns():
    class Bad(OfflineLLM):
        said = ["Te devolví 19,99 $", "Te devolví 13,99 $"]

        def _translate(self, p):
            return Translation(text=self.said.pop(0) if self.said else "nada")

    assert translate(Bad(), "I refunded $13.99", "es", "support") == {"text": "Te devolví 13,99 $", "problems": []}
    assert translate(Bad(), "I refunded $99.99", "es", "support")["problems"]
    assert translate(Bad(), "482913", "es", "member") == {"text": "482913", "problems": []}


def test_false_done_is_caught_through_the_english():
    """The phrase list only knows three languages. The English translation covers the rest."""
    assert check_reply("Le hemos devuelto el dinero.", [], [], "answer", "es", {}, "", "I have refunded you.")


def test_spanish_member_gets_spanish(chat):
    class Spanish(OfflineLLM):
        def _understand(self, p):
            return Understanding(language="es", issue="double_charge", reply_to_offer="yes" if p["offer_waiting"] else "none", english="x")

        def _respond(self, p):
            assert p["language"] == "Spanish"
            done = bool(p["finished"])
            return Reply(text="Listo, los 13,99 $ van en camino." if done else "¿Le devuelvo los 13,99 $?", english="Done." if done else "Shall I refund $13.99?", says_done=["refund_charge"] if done else [])

    turns, ledger = chat("true_duplicate", ["¿Por qué me cobraron dos veces?", "sí"], llm=Spanish())
    assert ledger == ["refund:ch_2"] and turns[-1].text.startswith("Listo") and turns[-1].language == "es" and turns[-1].trace["checks"] == []


def test_every_person_has_first_messages_and_labels_in_their_language():
    from streamco.evals.scenarios import markets, openers
    from streamco.worlds import WORLDS

    m = markets()
    for p in m["people"]:
        for block in ("labels", "moments"):
            assert set(m[block][p["lang"]]) == set(m[block]["en"]), p["name"]
        for w in WORLDS.values():
            first = openers()[w.key] | openers()["more"][w.issue]
            assert first["en"] and in_language(first[p["lang"]], p["lang"]), (p["name"], w.key)


def test_people_match_their_account(world):
    from streamco.db import load_rows, make_engine
    from streamco.evals.scenarios import markets
    from streamco.tools import SupportTools
    from streamco.worlds import WORLDS, personalise

    asha = next(p for p in markets()["people"] if p["key"] == "asha")
    e = make_engine()
    load_rows(e, personalise(WORLDS["takeover"].rows, asha))
    t = SupportTools(e, "acc_1")
    assert t.call("get_account")["name"] == "Asha" and t.call("get_account")["email"] == "a**a@example.com"
    assert [d["city"] for d in t.call("list_devices")["devices"]] == ["Bengaluru", "Lisbon"]  # the stranger stays where they are


def test_quality_chats_are_valid():
    from streamco.evals.scenarios import markets, test_chats
    from streamco.tools import SupportTools
    from streamco.worlds import WORLDS

    people = {p["key"] for p in markets()["people"]}
    assert len(test_chats()) == 10 and len({c["id"] for c in test_chats()}) == 10
    for c in test_chats():
        assert c["person"] in people and c["situation"] in WORLDS and c["lines"]
        assert set(c.get("never", [])) <= set(SupportTools.WRITES) and c.get("ask_first", 0) < len(c["lines"])
