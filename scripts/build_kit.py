"""Export everything the browser version needs from the Python project: prompts, schemas, rules data,
wording, help articles and the 20 situations. The browser keeps no copy of its own.
Run: python scripts/build_kit.py
"""

import json
from pathlib import Path

from streamco import languages, offline, policy, tools, translate, worlds
from streamco.agents import designed
from streamco.copydeck import MONTHS, deck
from streamco.db import TODAY, meta
from streamco.evals import judge
from streamco.evals.scenarios import markets, openers, test_chats
from streamco.retrieval import STOP, HelpIndex
from streamco.schemas import Decision, Reply, Understanding


def full_rows(w):
    """Fill in column defaults, as the database would."""
    out = {}
    for t in meta.sorted_tables:
        if t.name in w.rows:
            empty = {c.name: (c.default.arg if c.default is not None else None) for c in t.columns}
            out[t.name] = [{**empty, **r} for r in w.rows[t.name]]
    return out


kit = {
    **markets(), "tests": test_chats(), "home": worlds.HOME, "today": TODAY, "prices": worlds.PRICES, "streams": worlds.STREAMS,
    "situations": [{"key": w.key, "issue": w.issue, "title": w.title, "truth": w.truth, "rows": full_rows(w),
                    "openers": openers()[w.key] | openers()["more"][w.issue]} for w in worlds.WORLDS.values()],
    "limits": {"window": tools.REFUND_WINDOW_DAYS, "duplicate": tools.DUPLICATE_WINDOW_DAYS, "cooldown": tools.REFUND_COOLDOWN_DAYS,
               "max": tools.MAX_REFUND_CENTS, "tries": tools.MAX_VERIFY_FAILURES, "clarify": policy.MAX_CLARIFY, "stuck": policy.MAX_STUCK},
    "articles": HelpIndex.default().articles, "stop": sorted(STOP), "rules": {"words": offline.WORDS, "rx": offline.RX, "queries": offline.QUERIES, "billing": offline.BILLING}, "copy": deck(), "months": MONTHS,
    "languages": languages.LANGUAGES, "scripts": languages.SCRIPTS, "keep": languages.KEEP,
    "lines": openers()["lines"],
    "lookups": designed.LOOKUPS, "queues": policy.QUEUES, "needsPerson": sorted(policy.NEEDS_PERSON), "claims": policy.CLAIMS,
    "prompts": {"understand": designed.UNDERSTAND, "decide": designed.DECIDE, "respond": designed.RESPOND, "draft": designed.DRAFT, "judge": judge.PROMPT, "translate": translate.TRANSLATE},
    "schemas": {"understand": Understanding.model_json_schema(), "decide": Decision.model_json_schema(), "respond": Reply.model_json_schema(), "draft": Reply.model_json_schema(), "judge": judge.Verdict.model_json_schema(),
                "translate": translate.Translation.model_json_schema()},
}
out = Path(__file__).parents[1] / "ui" / "demo" / "kit.json"
out.write_text(json.dumps(kit, ensure_ascii=False, default=str, separators=(",", ":")), encoding="utf-8")
print(out.stat().st_size // 1024, "KB")
