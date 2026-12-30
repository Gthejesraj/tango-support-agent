"""Record what the model said and what Python did, for ui/parity.ts to compare. Prints JSON."""

import json
import sys

from streamco.agents.designed import DesignedAgent
from streamco.db import ledger_actions, load_rows, make_engine
from streamco.evals.scenarios import markets, openers
from streamco.offline import OfflineLLM
from streamco.schemas import Action, Decision, Reply
from streamco.tools import SupportTools
from streamco.worlds import WORLDS, personalise


class Recorder(OfflineLLM):
    def __init__(self):
        self.said = []

    def structured(self, task, schema, system, payload):
        out = super().structured(task, schema, system, payload)
        self.said.append([task, out.model_dump()])
        return out


class Reckless(Recorder):
    """Tries to act without asking, and claims things that never happened."""

    def _decide(self, p):
        return Decision(move="act", actions=[Action(name="refund_charge", charge_id="ch_1"), Action(name="sign_out_all_devices")], draft="Refund it.")

    def _respond(self, p):
        return Reply(text="I've refunded you $500.00.", says_done=["refund_charge"])


TYPED = {  # what people really type when nobody hands them a button
    "en": ["hi", "i want my money back you took it twice", "ok", "my tv is not working now", "still not working", "how do i change my password", "same error"],
    "en2": ["cancel my membership", "yes", "change to duo", "how do i change my password?", "is someone in my account?", "i didn't get the code"],
    "en3": ["refund me", "why did you charge me", "wtf is this", "how do I add someone outside my home", "talk to an agent"],
    "hi": ["मुझे पैसे वापस चाहिए", "हाँ कर दो", "टीवी नहीं चल रहा", "अब भी नहीं"], "kn": ["ನನ್ನ ದುಡ್ಡು ವಾಪಸ್ ಬೇಕು", "ಸರಿ", "ಟಿವಿ ಪ್ಲೇ ಆಗ್ತಿಲ್ಲ", "ಮನುಷ್ಯರ ಜೊತೆ ಮಾತನಾಡಬೇಕು"],
}
def turn_of(agent, engine, llm, text):
    t = agent.reply(text)
    return ({"text": text, "model": llm.said, "want": {
        "reply": t.text, "language": t.language, "move": t.trace["decision"]["move"], "rules": t.trace["rules"], "ask": t.trace["ask_sorted"], "sorted": t.trace["sorted"], "checks": t.trace["checks"],
        "ledger": ledger_actions(engine, "acc_1"), "sources": [x["id"] for x in t.trace["sources"]],
        "tools": [[x["tool"], x["args"], x["result"]] for x in t.trace["tools"]]}})


STEPS = [["go_ahead", "side", "thanks"], ["decline", "side", "person"], ["code", "go_ahead"], ["wrong_code", "no_email"], ["wrong_code", "code", "go_ahead"], ["new_tv", "thanks"], ["not_mine", "code", "go_ahead"], ["person"], ["go_ahead", "person"], ["stuck", "stuck"], ["go_ahead", "stuck", "sorted"]]
OPENED = [["that", "go_ahead", "sorted"], ["that", "stuck", "stuck"]]
WHO = {x: next(p for p in markets()["people"] if p["lang"] == x) for x in ("en", "hi", "kn")}
cases = []
for kind in (Recorder, Reckless):
    for w in WORLDS.values():
        for lang in ("en", "hi", "kn"):
            for steps in STEPS + OPENED if kind is Recorder else STEPS[:1]:
                engine, llm = make_engine(), kind()
                load_rows(engine, personalise(w.rows, WHO[lang]))
                agent, turns = DesignedAgent(llm, SupportTools(engine, "acc_1")), []
                first, words = agent.opening(), openers()["lines"] | {k: {x: markets()["moments"][x][k] for x in ("en", "hi", "kn")} for k in ("that", "stuck", "sorted")}
                started = steps[0] == "that"
                if started and not first:
                    engine.dispose()
                    continue
                if started:
                    agent.opened(first["issue"], "Is that it?")
                for text in [*([] if started else [openers()[w.key][lang]]), *(words[s][lang] for s in steps)]:
                    llm.said = []
                    turns.append(turn_of(agent, engine, llm, text))
                engine.dispose()
                cases.append({"id": f"{kind.__name__} {w.key}.{lang} {'/'.join(steps)}", "world": w.key, "person": WHO[lang]["key"], "opening": first, "opened": started, "turns": turns})
for w in WORLDS.values():
    for name, texts in TYPED.items():
        lang = name[:2]
        engine, llm = make_engine(), Recorder()
        load_rows(engine, personalise(w.rows, WHO[lang]))
        agent, turns = DesignedAgent(llm, SupportTools(engine, "acc_1")), []
        first = agent.opening()
        if first:
            agent.opened(first["issue"], "Is that it?")
        for text in texts:
            llm.said = []
            turns.append(turn_of(agent, engine, llm, text))
        engine.dispose()
        cases.append({"id": f"Typed {w.key}.{name}", "world": w.key, "person": WHO[lang]["key"], "opening": first, "opened": bool(first), "turns": turns})
json.dump(cases, sys.stdout, ensure_ascii=False, default=str)
