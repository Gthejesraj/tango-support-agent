"""Play every branch of the browser demo through the real agent and save the answers.

The demo has no server, so members pick from set replies. Each answer comes from the actual policy,
tools and database in offline mode. Run: python scripts/build_demo.py, then npm run build:demo in ui/
"""

import json
from pathlib import Path

from streamco.agents.designed import DesignedAgent
from streamco.api import _account
from streamco.copydeck import LANGS
from streamco.db import load_rows, make_engine
from streamco.evals.scenarios import markets, openers
from streamco.offline import OfflineLLM
from streamco.tools import SupportTools
from streamco.worlds import WORLDS

NEXT = {
    "confirm": ["go_ahead", "decline", "side", "person"], "verify": ["code", "wrong_code", "no_email", "person"],
    "clarify": ["new_tv", "not_mine", "person"], "answer": ["side", "thanks", "person"], "act": ["side", "thanks", "person"],
}
DEPTH = 5
LINES = openers()["lines"]


def play(world, lang, path):
    engine = make_engine()
    load_rows(engine, world.rows)
    start = _account(engine)
    agent = DesignedAgent(OfflineLLM(), SupportTools(engine, "acc_1"))
    turn = agent.reply(openers()[world.key][lang])
    for step in path:
        turn = agent.reply(LINES[step][lang])
    account = _account(engine)
    engine.dispose()
    t = turn.trace
    trace = {k: t[k] for k in ("decision", "rules", "tools", "sources", "checks")}
    return start, {"text": turn.text, "ended": turn.ended, "trace": trace, "account": account}


pool: dict[str, int] = {}  # many branches share an answer, so store each one once


def keep(value) -> int:
    return pool.setdefault(json.dumps(value, ensure_ascii=False, sort_keys=True, default=str), len(pool))


chats, count = {}, 0
for world in WORLDS.values():
    for lang in LANGS:
        nodes, queue = {}, [()]
        while queue:
            path = queue.pop(0)
            start, answer = play(world, lang, path)
            move = answer["trace"]["decision"]["move"]
            options = [] if answer["ended"] or len(path) + 1 >= DEPTH else [o for o in NEXT.get(move, []) if o not in path]
            answer["account"], answer["trace"]["tools"] = keep(answer["account"]), [keep(x) for x in answer["trace"]["tools"]]
            nodes["/".join(path)] = [keep(answer), options]
            queue += [(*path, o) for o in options]
            count += 1
        chats[f"{world.key}.{lang}"] = {"start": keep(start), "nodes": nodes}

info = {
    **markets(), "model": "offline demo rules", "offline": True, "versions": ["C"], "languages": LANGS,
    "situations": [{"key": w.key, "issue": w.issue, "title": w.title, "truth": w.truth, "openers": openers()[w.key]} for w in WORLDS.values()],
}
out = Path(__file__).parents[1] / "ui" / "demo" / "demo-data.json"
out.write_text(json.dumps({"info": info, "lines": LINES, "pool": [json.loads(x) for x in pool], "chats": chats}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print(count, "answers,", len(pool), "stored,", out.stat().st_size // 1024, "KB")
