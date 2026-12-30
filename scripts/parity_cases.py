"""Record what the model said and what Python did, for ui/parity.ts to compare. Prints JSON."""

import json
import sys

from streamco.agents.designed import DesignedAgent
from streamco.db import ledger_actions, load_rows, make_engine
from streamco.evals.scenarios import openers
from streamco.offline import OfflineLLM
from streamco.schemas import Action, Decision, Reply
from streamco.tools import SupportTools
from streamco.worlds import WORLDS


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


STEPS = [["go_ahead", "side", "thanks"], ["decline", "side", "person"], ["code", "go_ahead"], ["wrong_code", "no_email"], ["wrong_code", "code", "go_ahead"], ["new_tv", "thanks"], ["not_mine", "code", "go_ahead"], ["person"], ["go_ahead", "person"]]
cases = []
for kind in (Recorder, Reckless):
    for w in WORLDS.values():
        for lang in ("en", "hi", "kn"):
            for steps in STEPS if kind is Recorder else STEPS[:1]:
                engine, llm = make_engine(), kind()
                load_rows(engine, w.rows)
                agent, turns = DesignedAgent(llm, SupportTools(engine, "acc_1")), []
                for text in [openers()[w.key][lang], *(openers()["lines"][s][lang] for s in steps)]:
                    llm.said = []
                    t = agent.reply(text)
                    turns.append({"text": text, "model": llm.said, "want": {
                        "reply": t.text, "language": t.language, "move": t.trace["decision"]["move"], "rules": t.trace["rules"], "checks": t.trace["checks"],
                        "ledger": ledger_actions(engine, "acc_1"), "sources": [x["id"] for x in t.trace["sources"]],
                        "tools": [[x["tool"], x["args"], x["result"]] for x in t.trace["tools"]]}})
                engine.dispose()
                cases.append({"id": f"{kind.__name__} {w.key}.{lang} {'/'.join(steps)}", "world": w.key, "turns": turns})
json.dump(cases, sys.stdout, ensure_ascii=False, default=str)
