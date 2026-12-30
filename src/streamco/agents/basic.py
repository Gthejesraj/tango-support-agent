"""Version B: one prompt, every tool, help search. A fair baseline with sensible instructions."""

from __future__ import annotations

import inspect
import json

from ..copydeck import detect_language
from ..schemas import Turn
from ..tools import SupportTools, ToolError, ToolTimeout

PROMPT = """You are the support assistant for StreamCo, a streaming service. Help the member solve their problem using the tools.
Be accurate, friendly and brief. Reply in the member's language. Look at their account before answering, and use search_help for policies.
Ask before you change anything on the account. Verify the member before security changes.
If you cannot solve it, use create_handoff to pass it to a person."""
MAX_STEPS = 8


def tool_specs() -> list[dict]:
    specs = []
    for name in [*SupportTools.READS, *SupportTools.WRITES]:
        fn = getattr(SupportTools, name)
        params = [p for p in inspect.signature(fn).parameters.values() if p.name != "self"]
        specs.append({"type": "function", "function": {
            "name": name, "description": fn.__doc__,
            "parameters": {"type": "object", "properties": {p.name: {"type": "string"} for p in params},
                           "required": [p.name for p in params if p.default is p.empty]}}})
    return specs


class BasicAgent:
    name = "B"

    def __init__(self, llm, tools: SupportTools):
        self.llm, self.tools = llm, tools
        self.messages: list[dict] = [{"role": "system", "content": PROMPT}]
        self.specs = tool_specs()

    def reply(self, text: str) -> Turn:
        self.messages.append({"role": "user", "content": text})
        log: list[dict] = []
        content = ""
        for _ in range(MAX_STEPS):
            m = self.llm.chat(self.messages, self.specs)
            calls, content = m.get("tool_calls") or [], m.get("content") or ""
            self.messages.append({"role": "assistant", "content": content, **({"tool_calls": calls} if calls else {})})
            if not calls:
                break
            for call in calls:
                name = call["function"]["name"]
                try:
                    args = json.loads(call["function"].get("arguments") or "{}")
                    out, ok = self.tools.call(name, args), True
                except (ToolError, ToolTimeout, json.JSONDecodeError) as e:
                    args, out, ok = {}, {"error": str(e)}, False
                log.append({"tool": name, "args": args, "ok": ok, "result": out})
                self.messages.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(out, ensure_ascii=False)})
        done = [x["tool"] for x in log if x["ok"] and x["tool"] in SupportTools.WRITES]
        return Turn(text=content or "...", language=detect_language(content), trace={"tools": log, "done": done},
                    ended="create_handoff" in done)
