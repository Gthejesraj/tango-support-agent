"""Small web API behind the demo UI. One private demo account per chat, kept in memory."""

from __future__ import annotations

import os
import secrets
import threading
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import Engine, select

from .agents.designed import DesignedAgent
from .db import drop_session, handoffs, ledger_actions, load_rows, session_engine
from .evals.run import AGENTS
from .evals.scenarios import markets, openers, test_chats
from .languages import LANGUAGES, resolve
from .llm import LLMError, from_env
from .mcp_server import McpTools
from .offline import OfflineLLM
from .paths import ROOT
from .tools import SupportTools
from .translate import check_translation, translate
from .worlds import WORLDS, personalise

MAX_CHATS = 100
llm = from_env()  # also reads .env
DB_URL = os.getenv("DATABASE_URL") or "sqlite://"
app = FastAPI(title="StreamCo support agent")


@dataclass
class Chat:
    id: str
    agent: object
    engine: Engine
    tools: McpTools
    owner: str = "ai"  # ai | waiting | person
    lang: str = "en"
    lock: threading.Lock = field(default_factory=threading.Lock)


chats: OrderedDict[str, Chat] = OrderedDict()
chats_lock = threading.Lock()


class NewChat(BaseModel):
    situation: str
    version: str = "C"
    person: str = "maya"


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    desk_lang: str = Field("en", max_length=8)


class Opened(BaseModel):
    issue: str = Field(max_length=40)
    text: str = Field(max_length=400)


class DeskLang(BaseModel):
    desk_lang: str = Field("en", max_length=8)


class Owner(BaseModel):
    owner: Literal["ai", "person"]


class Lines(BaseModel):
    texts: list[str] = Field(max_length=60)
    to: str = Field(max_length=8)


@app.get("/api/info")
def info() -> dict:
    offline = isinstance(llm, OfflineLLM)
    return {
        "model": llm.name, "offline": offline, "versions": ["A", "C"] if offline else ["A", "B", "C"], **markets(), "tests": test_chats(), "languages": {k: v[0] for k, v in LANGUAGES.items()},
        "situations": [{"key": w.key, "issue": w.issue, "title": w.title, "truth": w.truth, "openers": openers()[w.key] | openers()["more"][w.issue]} for w in WORLDS.values()],
    }


def _account(engine: Engine) -> dict:
    tools = SupportTools(engine, "acc_1")
    with engine.connect() as c:
        packets = [dict(r) for r in c.execute(select(handoffs.c.queue, handoffs.c.priority, handoffs.c.packet)).mappings()]
    return {**tools.call("get_account"), **tools.call("list_charges"), **tools.call("list_devices"),
            "ledger": ledger_actions(engine, "acc_1"), "handoffs": packets}


@app.post("/api/chats")
def start(body: NewChat) -> dict:
    if body.situation not in WORLDS or body.version not in AGENTS:
        raise HTTPException(404, "Unknown situation or version")
    if body.version == "B" and isinstance(llm, OfflineLLM):
        raise HTTPException(400, "Version B needs a real model")
    cid = secrets.token_hex(8)
    engine = session_engine(DB_URL, cid)
    who = next((p for p in markets()["people"] if p["key"] == body.person), None)
    load_rows(engine, personalise(WORLDS[body.situation].rows, who))
    tools = McpTools(SupportTools(engine, "acc_1"))
    agent = DesignedAgent(llm, tools, who["lang"] if who else "en") if body.version == "C" else AGENTS[body.version](llm, tools)
    with chats_lock:
        chats[cid] = Chat(cid, agent, engine, tools)
        old = [chats.popitem(last=False)[1] for _ in range(len(chats) - MAX_CHATS)]
    for c in old:
        c.tools.close()
        drop_session(c.engine, DB_URL, c.id)
    return {"id": cid, "account": _account(engine), "owner": "ai", "opening": chats[cid].agent.opening() if body.version == "C" else None}


def _chat(cid: str) -> Chat:
    chat = chats.get(cid)
    if not chat:
        raise HTTPException(404, "That chat is gone. Start a new one.")
    return chat


def _seen(text: str, lang: str, to: str, speaker: str, english: str = "") -> dict | None:
    """What the other side reads. None when both sides use the same language or there is no model to translate."""
    if lang == to:
        return None
    if to == "en" and english:
        return {"text": english, "problems": check_translation(text, english, "en")}
    if isinstance(llm, OfflineLLM):
        return {"text": text, "problems": ["Not translated. Offline demo mode has no model."]}
    return translate(llm, text, to, speaker)


@app.exception_handler(LLMError)
def model_down(_, __) -> JSONResponse:
    return JSONResponse({"detail": "The model did not answer. Check AGENT_BASE_URL, AGENT_MODEL and the key."}, 502)


@app.post("/api/chats/{cid}/messages")
def member_says(cid: str, body: Message) -> dict:
    """A message from the member. The agent answers unless a person has the chat."""
    chat = _chat(cid)
    with chat.lock:
        if chat.owner != "ai":
            chat.lang = resolve(body.text, chat.lang, chat.lang)
            if hasattr(chat.agent, "note"):
                chat.agent.note("member", body.text)
            return {"language": chat.lang, "owner": chat.owner, "account": _account(chat.engine), "reply": None,
                    "member_seen": _seen(body.text, chat.lang, body.desk_lang, "member")}
        turn = chat.agent.reply(body.text)
        chat.lang = turn.language
        if (turn.trace.get("decision") or {}).get("handoff") or "create_handoff" in turn.trace.get("done", []):
            chat.owner = "waiting"
        return {
            "language": chat.lang, "owner": chat.owner, "account": _account(chat.engine),
            "member_seen": _seen(body.text, chat.lang, body.desk_lang, "member", (turn.trace.get("understood") or {}).get("english", "")),
            "reply": {"text": turn.text, "trace": turn.trace, "seen": _seen(turn.text, chat.lang, body.desk_lang, "support", turn.trace.get("english", ""))},
        }


@app.post("/api/chats/{cid}/opened")
def opened(cid: str, body: Opened) -> dict:
    """The member agreed with our first guess, so the agent should know what they are agreeing to."""
    _chat(cid).agent.opened(body.issue, body.text)
    return {}


@app.post("/api/chats/{cid}/draft")
def draft(cid: str, body: DeskLang) -> dict:
    return {"text": _chat(cid).agent.draft(body.desk_lang)}


@app.post("/api/chats/{cid}/owner")
def set_owner(cid: str, body: Owner) -> dict:
    chat = _chat(cid)
    chat.owner = body.owner
    return {"owner": chat.owner}


@app.post("/api/chats/{cid}/desk")
def person_says(cid: str, body: Message) -> dict:
    """A message from the support person, sent to the member in the member's language."""
    chat = _chat(cid)
    with chat.lock:
        if chat.owner != "person":
            raise HTTPException(409, "Take over the chat first.")
        sent = _seen(body.text, body.desk_lang, chat.lang, "support")
        text = sent["text"] if sent else body.text
        # Read it back in the person's own language, so they can catch a wrong meaning.
        back = translate(llm, text, body.desk_lang, "support")["text"] if sent and not isinstance(llm, OfflineLLM) else None
        if hasattr(chat.agent, "note"):
            chat.agent.note("agent", text)
        return {"text": text, "problems": sent["problems"] if sent else [], "reads_back": back}


@app.post("/api/translate")
def translate_lines(body: Lines) -> dict:
    """Used when the support person switches their own language."""
    return {"lines": [_seen(t, "", body.to, "member") for t in body.texts]}


ui = ROOT / "ui" / "dist"
if ui.exists():
    app.mount("/", StaticFiles(directory=ui, html=True), name="ui")
