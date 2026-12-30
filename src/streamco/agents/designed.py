"""Version C: the designed agent, as a LangGraph graph.

    understand -> look_up -> decide -> gate -> act (only after a yes) -> respond

The model handles language and judgement. Code handles permission, truth and money.
"""

from __future__ import annotations

from typing import Any, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from .. import languages
from ..copydeck import LANGS, say
from ..languages import in_language, resolve
from ..llm import LLM
from ..policy import check_reply, gate
from ..retrieval import current_only
from ..schemas import Action, Decision, Reply, Turn, Understanding
from ..tools import SupportTools, ToolError, ToolTimeout
from ..translate import translate

LOOKUPS = {
    "double_charge": ["list_charges"],
    "cancelled_but_billed": ["list_charges", "find_related_accounts"],
    "plan_change": ["list_charges"],
    "playback": ["list_devices", "check_service_status"],
    "account_security": ["list_devices"],
    "other": [],
}

UNDERSTAND = """You read messages from members of StreamCo, a streaming service. Members write in any language, sometimes in Latin letters or mixed with English.
Report what the newest message means. Use the history only for context. Do not solve anything."""

DECIDE = """You choose the next move for StreamCo's support agent. You get the member's message, the history and evidence read from their account a moment ago.

Moves
- answer: the evidence explains the problem and nothing needs to change.
- confirm: a change would fix it. List every change to offer. The member is asked before anything runs.
- clarify: you need one thing only the member knows. Never ask for anything in the evidence or already said.
- verify: someone else may be in the account and the member is not verified yet.
- escalate: a person has to decide.

How to think
- Trust the evidence over the member's description. Tell them kindly when the two differ.
- "Charged twice": a pending hold is not a payment. A plan_upgrade charge is not a duplicate. Offer a refund only when looks_duplicate is true, and only for one of the pair.
- "Cancelled but billed": compare the cancel date with the charge date, look for a cancellation that was never finished, then for another account on the same card. If the cancellation was never finished, offer to cancel and to refund together. You cannot change the other account.
- Upgrades start now. Downgrades start on the renewal date. Say which.
- If a refund is outside the window, say so plainly and say what they can still do.
- Playback: check for an outage first, then an unsupported TV, then the app version, then streams in use. During an outage do not suggest resets. If a live event is on, lead with the fastest way to watch it now.
- Security: a new device in their usual city may be their own. Ask before treating it as a stranger. Once verified, offer sign_out_all_devices.
- Put exact amounts, dates and names from the evidence in `draft`. Never promise something you cannot see."""

RESPOND = """You write the message the member sees. You are StreamCo's support assistant.

Style
- Write in {language}, the way a kind, capable person would say it out loud. Compose it in that language, do not translate. Use the polite form a company would use, such as आप, ನೀವು, usted, vous or Sie. Keep the loan words people really say. Keep plan names, error codes and amounts as they are, with amounts in dollars.
- Lead with the answer. Two to four short sentences. One question at most.
- If they are upset, own the problem in a few words and get to the fix. Do not lecture or over-apologise.
- No lists, no markdown, no emoji, no "I understand your frustration".

Truth
- `finished` is the only list of things that are done. Everything in `offer` is NOT done: ask for a clear yes.
- If something is in `failed`, say it did not go through.
- If `handoff` is set, say which team is taking it and why, and that they won't need to repeat themselves.
- If `side_question` is set, answer it in one sentence from `help`, or say you're not sure.
- Use only facts, amounts and dates in the payload. Fill says_done with the tool names of changes your text says are finished. Fill english with an exact translation unless the text is English."""


class State(TypedDict, total=False):
    # kept between turns
    history: list[dict]
    lang: str
    issue: str
    pending: list[dict]
    clarify_streak: int
    problem: str  # their problem in one English sentence, kept for a handoff
    done: list[str]
    # rebuilt every turn
    said: str
    u: dict
    evidence: dict
    decision: dict
    notes: list[str]
    outcomes: list[dict]
    tools: list[dict]
    reply: str
    english: str
    checks: list[str]
    ended: bool


class DesignedAgent:
    name = "C"

    def __init__(self, llm: LLM, tools: SupportTools):
        self.llm, self.tools = llm, tools
        self.graph = self._build()
        self.config: dict[str, Any] = {"configurable": {"thread_id": "conversation"}}

    def _build(self):
        g = StateGraph(State)
        for name in ("understand", "look_up", "decide", "act", "respond"):
            g.add_node(name, getattr(self, "_" + name))
        g.add_node("gate", self._gate)
        g.add_edge(START, "understand")
        g.add_edge("understand", "look_up")
        g.add_edge("look_up", "decide")
        g.add_edge("decide", "gate")
        g.add_conditional_edges("gate", lambda s: "act" if s["decision"]["move"] in ("act", "verify", "escalate") else "respond", ["act", "respond"])
        g.add_edge("act", "respond")
        g.add_edge("respond", END)
        return g.compile(checkpointer=InMemorySaver())

    def reply(self, text: str) -> Turn:
        s = self.graph.invoke({"said": text, "outcomes": [], "tools": [], "notes": [], "checks": []}, self.config)
        trace = {
            "understood": s["u"], "issue": s["issue"], "decision": s["decision"], "rules": s["notes"], "tools": s["tools"],
            "sources": [{k: a[k] for k in ("id", "title", "updated")} for a in s["evidence"]["help"]],
            "offer": s["pending"], "outcomes": s["outcomes"], "checks": s["checks"], "done": s["done"], "english": s["english"],
        }
        return Turn(text=s["reply"], language=s["lang"], trace=trace, ended=s["ended"])

    def note(self, role: str, text: str) -> None:
        """Remember what was said while a person had the chat, so the agent can pick it up again."""
        s = self.graph.get_state(self.config).values
        self.graph.update_state(self.config, {"history": [*s.get("history", []), {"role": role, "text": text}], "pending": []}, as_node="respond")

    # ---- tools ----
    def _read(self, name: str, log: list, args: dict | None = None) -> dict:
        for _ in range(2):  # one retry, then say we could not see it
            try:
                out = self.tools.call(name, args)
                log.append({"tool": name, "args": args or {}, "ok": True, "result": out})
                return out
            except ToolTimeout:
                log.append({"tool": name, "args": args or {}, "ok": False, "result": "timed out"})
        return {"unavailable": True}

    def _happened(self, a: Action, log: list) -> bool:
        """After a timeout, look at the account to see whether the change went through."""
        if a.name == "refund_charge":
            rows = self._read("list_charges", log).get("charges", [])
            return any(c["id"] == a.charge_id and c["status"] == "refunded" for c in rows)
        if a.name in ("change_plan", "cancel_membership"):
            acc = self._read("get_account", log)
            return acc.get("status") == "cancelled" if a.name == "cancel_membership" else a.plan in (acc.get("plan"), acc.get("next_plan"))
        left = self._read("list_devices", log).get("devices")
        return left is not None and (not left if a.name == "sign_out_all_devices" else all(x["id"] != a.device_id for x in left))

    def _write(self, name: str, args: dict, log: list, action: Action | None = None) -> dict:
        for _ in range(2):
            try:
                out = self.tools.call(name, args)
                log.append({"tool": name, "args": args, "ok": True, "result": out})
                return {"tool": name, "status": "done", "result": out, "args": args}
            except ToolError as e:
                log.append({"tool": name, "args": args, "ok": False, "result": e.code})
                return {"tool": name, "status": "failed", "why": e.code, "args": args}
            except ToolTimeout:
                log.append({"tool": name, "args": args, "ok": False, "result": "timed out"})
                if action and self._happened(action, log):
                    return {"tool": name, "status": "done", "result": {"found_done_after_timeout": True}, "args": args}
        return {"tool": name, "status": "failed", "why": "timed_out", "args": args}

    # ---- nodes ----
    def _understand(self, s: State) -> dict:
        history, prev = s.get("history", []), s.get("lang", "en")
        u = self.llm.structured("understand", Understanding, UNDERSTAND, {
            "history": history[-8:], "message": s["said"], "issue_so_far": s.get("issue", "other"),
            "offer_waiting": s.get("pending") or None, "language_so_far": prev})
        lang = resolve(s["said"], u.language, prev)
        before = s.get("issue", "other")
        return {"u": u.model_dump(), "lang": lang, "issue": u.issue if u.issue != "other" else before,
                "pending": s.get("pending") or [], "done": s.get("done") or [], "clarify_streak": s.get("clarify_streak", 0),
                "problem": s.get("problem") or (u.summary if u.issue != "other" else ""),
                "history": [*history, {"role": "member", "text": s["said"]}]}

    def _look_up(self, s: State) -> dict:
        log, u = list(s["tools"]), Understanding(**s["u"])
        ev: dict[str, Any] = {"get_account": self._read("get_account", log)}
        for name in LOOKUPS[s["issue"]]:
            ev[name] = self._read(name, log)
        if u.code and ev["get_account"].get("code_sent") and not ev["get_account"].get("verified"):
            out = self._write("verify_code", {"code": u.code}, log)
            ev["code_check"] = out.get("result") or {"verified": False, "why": out.get("why")}
            ev["get_account"] = self._read("get_account", log)
        errors = " ".join(d["last_error"] or "" for d in ev.get("list_devices", {}).get("devices", []))
        found, seen = [], set()
        for q in (f"{u.help_query or u.summary} {errors}", u.side_question):
            for a in current_only(self._read("search_help", log, {"query": q}).get("articles", [])) if q.strip() else []:
                if a["id"] not in seen:
                    seen.add(a["id"])
                    found.append(a)
        ev["help"] = found
        return {"evidence": ev, "tools": log}

    def _decide(self, s: State) -> dict:
        u = Understanding(**s["u"])
        if (s["pending"] and u.reply_to_offer == "yes") or u.wants_person:
            return {"decision": Decision(move="act" if s["pending"] else "escalate").model_dump()}  # the gate takes it from here
        d = self.llm.structured("decide", Decision, DECIDE, {
            "history": s["history"][-8:], "member": s["u"], "issue": s["issue"], "evidence": s["evidence"],
            "offer_waiting": s["pending"] or None, "done_so_far": s["done"], "language": s["lang"]})
        return {"decision": d.model_dump()}

    def _gate(self, s: State) -> dict:
        d, notes = gate(Decision(**s["decision"]), Understanding(**s["u"]), s["issue"], s["evidence"], s["pending"], s["clarify_streak"])
        pending = [a.model_dump() for a in d.actions] if d.move == "confirm" else []
        if d.move in ("clarify", "answer") and s["pending"] and s["u"]["reply_to_offer"] in ("unclear", "none"):
            pending = s["pending"]  # they asked something else first, the offer still stands
        streak = s["clarify_streak"] + 1 if d.move == "clarify" else 0
        return {"decision": d.model_dump(), "notes": notes, "pending": pending, "clarify_streak": streak}

    def _act(self, s: State) -> dict:
        d, log, out = Decision(**s["decision"]), list(s["tools"]), []
        handoff, ev = d.handoff, dict(s["evidence"])
        if d.move == "verify" and not ev["get_account"].get("code_sent"):
            r = self._write("send_verification_code", {}, log)
            out.append(r)
            if r["status"] == "failed":
                handoff = Decision(move="escalate", handoff={"queue": "security", "priority": "urgent", "why": "failed",
                                   "open_question": "The code could not be sent. Confirm who the member is another way."}).handoff
        for a in d.actions if d.move == "act" else []:
            out.append(self._write(a.name, a.args(), log, a))
        failed = [r["tool"] for r in out if r["status"] == "failed"]
        if d.move == "act" and failed:
            queue = {"playback": "technical", "account_security": "security"}.get(s["issue"], "billing")
            handoff = Decision(move="escalate", handoff={"queue": queue, "why": "failed", "open_question": f"Please finish: {', '.join(failed)}."}).handoff
        elif any(r["tool"] == "sign_out_all_devices" and r["status"] == "done" for r in out):
            handoff = Decision(move="escalate", handoff={"queue": "security", "priority": "urgent", "why": "takeover",
                               "open_question": "How did they get in, and is anything else affected?"}).handoff
        if handoff:
            hidden = ("create_handoff", "send_verification_code", "verify_code")
            earlier = [x for x in s["done"] if x not in hidden]
            nothing = "Read the account." if earlier else "Read the account. Changed nothing."
            tried = (f"Done earlier: {', '.join(earlier)}. " if earlier else "") + ("; ".join(f"{r['tool']} {' '.join(r['args'].values())}".strip() + f": {r['status']}" for r in out) or nothing)
            latest = "" if s["u"]["summary"] == s["problem"] else f" Latest: {s['u']['summary']}"
            out.append(self._write("create_handoff", {
                "queue": handoff.queue, "priority": handoff.priority, "tried": tried, "open_question": handoff.open_question,
                "summary": f"{s['problem'] or s['u']['summary']}{latest} Speaks {languages.name(s['lang'])}. {_facts(ev)}"}, log))
            if out[-1]["status"] == "failed":  # never say a person has it when nobody does
                handoff = None
        names = [r["tool"] for r in out if r["status"] == "done"]
        d = d.model_copy(update={"handoff": handoff})
        return {"outcomes": out, "tools": log, "done": [*s["done"], *names], "decision": d.model_dump()}

    def _respond(self, s: State) -> dict:
        d, u, lang = s["decision"], s["u"], s["lang"]
        shown = [r for r in s["outcomes"] if r["tool"] not in ("create_handoff", "send_verification_code", "verify_code")]
        payload = {
            "language": languages.name(lang), "history": s["history"][-6:], "move": d["move"], "point": d["draft"], "upset": u["upset"],
            "finished": [r for r in shown if r["status"] == "done"], "failed": [r for r in shown if r["status"] == "failed"],
            "offer": s["pending"], "handoff": d["handoff"], "side_question": u["side_question"], "evidence": s["evidence"],
            "template": template_reply(s), "problems": [],
        }
        if d["move"] == "verify":
            payload["point"] = "Name the unknown device, city and date. Say a 6 digit code was sent to the masked email and ask for it."
        lost = any(r["tool"] == "create_handoff" and r["status"] == "failed" for r in s["outcomes"])
        if lost:
            payload["point"] = "The handoff did not go through. Say nobody has this yet and ask them to message again in a few minutes."
        said = " ".join(h["text"] for h in s["history"])
        # Tool results were read before the change, so amounts in outcomes count as evidence too.
        facts = {**s["evidence"], "outcomes": s["outcomes"]}
        checks: list[str] = []
        for _ in range(2):
            r = self.llm.structured("respond", Reply, RESPOND.format(language=languages.name(lang)), payload)
            problems = check_reply(r.text, r.says_done, s["done"], d["move"], lang, facts, said, r.english)
            if not problems:
                text, english = r.text, r.english
                break
            checks += problems
            payload["problems"] = problems
        else:
            text, english = payload["template"], template_reply({**s, "lang": "en"})
            checks.append("used the safe template instead")
            if lang not in LANGS:  # the template is English, so translate it with the number checks on
                t = translate(self.llm, text, lang, "support")
                text = t["text"] if not t["problems"] else text
        ended = bool(d["handoff"]) or (u["finished"] and not s["pending"])
        return {"reply": text, "english": english, "checks": checks, "ended": ended, "history": [*s["history"], {"role": "agent", "text": text}]}


def _facts(ev: dict) -> str:
    """The account in one line a person can scan."""
    parts = [f"{c['id']} {c['amount']} on {c['date']}, {c['status']}{', looks duplicate' if c['looks_duplicate'] else ''}"
             for c in ev.get("list_charges", {}).get("charges", [])]
    parts += [f"{x['id']} {x['name']} in {x['city']}, first seen {x['first_seen']}" for x in ev.get("list_devices", {}).get("devices", [])]
    parts += [ev["get_account"]["note"]] if ev["get_account"].get("note") else []
    return "On the account: " + "; ".join(parts) if parts else ""


def _describe(a: dict, ev: dict, lang: str) -> str:
    if a["name"] == "refund_charge":
        amount = next((c["amount"] for c in ev["list_charges"]["charges"] if c["id"] == a["charge_id"]), "")
        return say("do_refund", lang, amount=amount)
    if a["name"] == "change_plan":
        return say("do_plan", lang, new=a["plan"])
    if a["name"] == "sign_out_device":
        return say("do_sign_out", lang, device=_device(ev, a["device_id"]))
    return say("do_cancel" if a["name"] == "cancel_membership" else "do_sign_out_all", lang)


def _device(ev: dict, device_id: str | None) -> str:
    return next((x["name"] for x in ev.get("list_devices", {}).get("devices", []) if x["id"] == device_id), "device")


def _done_line(r: dict, ev: dict, lang: str) -> str:
    acc, args = ev["get_account"], r["args"]
    if r["tool"] == "refund_charge":
        amount = next((c["amount"] for c in ev["list_charges"]["charges"] if c["id"] == args["charge_id"]), "")
        return say("done_refund", lang, amount=amount)
    if r["tool"] == "cancel_membership":
        return say("done_cancel", lang, date=acc["renews_on"])
    if r["tool"] == "change_plan":
        up = {"Solo": 0, "Duo": 1, "House": 2}
        now = up[args["plan"]] > up[acc["plan"]]
        return say("done_plan_now" if now else "done_plan_later", lang, new=args["plan"], plan=acc["plan"], date=acc["renews_on"])
    if r["tool"] == "sign_out_device":
        return say("done_sign_out", lang, device=_device(ev, args["device_id"]))
    return say("done_sign_out_all", lang)


def newest_device(ev: dict) -> dict | None:
    rows = ev.get("list_devices", {}).get("devices", [])
    return max(rows, key=lambda x: x["first_seen"]) if rows else None


def template_reply(s: State) -> str:
    """Plain wording built only from what the database shows. The fallback when the model's text fails a check."""
    d, ev, lang, parts = s["decision"], s["evidence"], s["lang"], []
    draft = d["draft"] if d["draft"] and in_language(d["draft"], lang) else ""
    and_ = {"en": " and ", "hi": " और ", "kn": " ಮತ್ತು "}.get(lang, " and ")
    if s["u"]["finished"] and d["move"] == "answer":
        return say("goodbye", lang)
    shown = [r for r in s["outcomes"] if r["tool"] not in ("create_handoff", "send_verification_code", "verify_code")]
    if d["move"] == "confirm":
        parts.append(say("confirm_one", lang, found=draft, what=and_.join(_describe(a, ev, lang) for a in s["pending"])))
    elif d["move"] == "act":
        ok = [r for r in shown if r["status"] == "done"]
        parts += [_done_line(r, ev, lang) for r in ok]
        if len(ok) < len(shown):
            parts.append(say("partly_failed" if ok else "action_failed", lang))
    elif d["move"] == "verify" and not d["handoff"]:
        dev = newest_device(ev)
        if ev.get("code_check", {}).get("verified") is False:
            parts.append(say("wrong_code", lang))
        else:
            parts.append(say("ask_code", lang, device=dev["name"], city=dev["city"], date=dev["first_seen"], email=ev["get_account"]["email"]))
    else:
        if any(isinstance(v, dict) and v.get("unavailable") for v in ev.values()):
            parts.append(say("system_trouble", lang))
        if draft or d["move"] != "escalate":
            parts.append(draft or say("clarify_other", lang))
    if any(r["tool"] == "create_handoff" and r["status"] == "failed" for r in s["outcomes"]):
        return say("handoff_failed", lang)
    if d["handoff"]:
        h = d["handoff"]
        parts.append(say("handoff", lang, queue=say(f"queue_{h['queue']}", lang), why=say(f"why_{h['why']}", lang)))
    return " ".join(p.strip() for p in parts if p.strip())
