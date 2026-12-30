"""Record real runs of the agent for the project page (docs/index.html).

Uses offline demo mode, so the page shows the actual policy, tools and database, with hand-written
wording. Run again after changing any of them: python scripts/build_page.py
"""

import json
from pathlib import Path

from streamco.agents.designed import DesignedAgent
from streamco.db import ledger_actions, load_rows, make_engine
from streamco.evals.scenarios import openers
from streamco.offline import OfflineLLM
from streamco.tools import Fault, SupportTools
from streamco.worlds import WORLDS

YES = {k: v for k, v in openers()["lines"]["go_ahead"].items()}
SHOW = ["pending_hold", "true_duplicate", "upgrade_proration", "duplicate_over_limit"]
OPEN = {"en": "Why was I charged twice?", "hi": "मेरे कार्ड से दो बार पैसे क्यों कटे?", "kn": "ನನ್ನ ಕಾರ್ಡ್‌ನಿಂದ ಎರಡು ಬಾರಿ ಹಣ ಯಾಕೆ ಕಡಿತವಾಗಿದೆ?"}


def play(key, lang, faults=()):
    engine = make_engine()
    load_rows(engine, WORLDS[key].rows)
    tools = SupportTools(engine, "acc_1", list(faults))
    charges = [{k: c[k] for k in ("amount", "date", "kind", "status")} for c in tools.call("list_charges")["charges"]]
    agent, text, out = DesignedAgent(OfflineLLM(), tools), OPEN[lang], []
    for _ in range(3):
        before = len(ledger_actions(engine, "acc_1"))
        t = agent.reply(text)
        out.append({"member": text, "agent": t.text, "changed": ledger_actions(engine, "acc_1")[before:]})
        if t.trace["decision"]["move"] != "confirm":
            break
        text = YES[lang]
    return {"title": WORLDS[key].title, "charges": charges, "turns": out}


data = {lang: {k: play(k, lang) for k in SHOW} | {"refund_down": play("true_duplicate", lang, [Fault("refund_charge", times=-1)])} for lang in OPEN}
data = {lang: {k: ({**v, "title": "Real duplicate, refund tool is down"} if k == "refund_down" else v) for k, v in d.items()} for lang, d in data.items()}
page = Path(__file__).parents[1] / "docs" / "index.html"
html = page.read_text(encoding="utf-8")
a, b = html.index("/*DATA*/") + 8, html.index("/*END*/")
page.write_text(html[:a] + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + html[b:], encoding="utf-8")
print("Recorded", sum(len(d) for d in data.values()), "chats")
