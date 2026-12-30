"""Version A: a scripted menu, the kind of bot most people already know."""

from __future__ import annotations

import re

from ..copydeck import detect_language, say
from ..schemas import Turn
from ..tools import SupportTools, ToolError, ToolTimeout

TOPICS = {"1": "script_billing", "2": "script_cancel", "3": "script_plan", "4": "script_playback", "5": "script_security"}
QUEUE = {"script_playback": "technical", "script_security": "security"}


class ScriptedAgent:
    name = "A"

    def __init__(self, llm, tools: SupportTools):
        self.tools, self.lang, self.topic = tools, None, None

    def reply(self, text: str) -> Turn:
        self.lang = detect_language(text, self.lang or "en") if self.lang is None else self.lang
        t, log, done = text.strip().upper(), [], []

        def run(name, args=None):
            try:
                out = self.tools.call(name, args)
            except (ToolError, ToolTimeout) as e:
                log.append({"tool": name, "args": args or {}, "ok": False, "result": str(e)})
                return None
            log.append({"tool": name, "args": args or {}, "ok": True, "result": out})
            done.append(name)
            return out

        msg, ended = None, False
        if t == "0":
            run("create_handoff", {"queue": QUEUE.get(self.topic, "billing"), "priority": "normal", "summary": f"Came from menu {self.topic}."})
            msg = say("handoff", self.lang, queue=say(f"queue_{QUEUE.get(self.topic, 'billing')}", self.lang), why=say("why_asked", self.lang))
            ended = True
        elif t == "REFUND":
            rows = (run("list_charges") or {}).get("charges") or [None]
            out = run("refund_charge", {"charge_id": rows[0]["id"]}) if rows[0] else None
            msg = say("done_refund", self.lang, amount=out["amount"]) if out else say("script_refused", self.lang)
        elif t == "CANCEL":
            out = run("cancel_membership")
            msg = say("done_cancel", self.lang, date=out["access_until"]) if out else say("script_refused", self.lang)
        elif t in ("SOLO", "DUO", "HOUSE"):
            out = run("change_plan", {"plan": t.title()})
            msg = say("done_plan_now", self.lang, new=t.title()) if out else say("script_refused", self.lang)
        elif re.fullmatch(r"[1-5]", t):
            self.topic = TOPICS[t]
            msg = say(self.topic, self.lang)
        return Turn(text=msg or say("menu", self.lang), language=self.lang, ended=ended,
                    trace={"tools": log, "done": [d for d in done if d in SupportTools.WRITES]})
