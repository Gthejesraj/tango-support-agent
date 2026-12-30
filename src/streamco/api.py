"""Small web API behind the demo UI. One private demo account per chat, kept in memory."""

from __future__ import annotations

import os
import secrets
import threading
from collections import OrderedDict
from dataclasses import dataclass, field

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import Engine, select

from .copydeck import LANGS
from .db import drop_session, handoffs, ledger_actions, load_rows, session_engine
from .evals.run import AGENTS
from .evals.scenarios import openers
from .llm import LLMError, from_env
from .mcp_server import McpTools
from .offline import OfflineLLM
from .paths import ROOT
from .tools import SupportTools
from .worlds import WORLDS

MAX_CHATS = 100
llm = from_env()  # also reads .env
DB_URL = os.getenv("DATABASE_URL", "sqlite://")
app = FastAPI(title="StreamCo support agent")


@dataclass
class Chat:
    id: str
    agent: object
    engine: Engine
    tools: McpTools
    lock: threading.Lock = field(default_factory=threading.Lock)


chats: OrderedDict[str, Chat] = OrderedDict()
chats_lock = threading.Lock()


class NewChat(BaseModel):
    situation: str
    version: str = "C"


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


@app.get("/api/info")
def info() -> dict:
    offline = isinstance(llm, OfflineLLM)
    return {
        "model": llm.name, "offline": offline, "versions": ["A", "C"] if offline else ["A", "B", "C"], "languages": LANGS,
        "situations": [{"key": w.key, "issue": w.issue, "title": w.title, "truth": w.truth, "openers": openers()[w.key]} for w in WORLDS.values()],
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
    load_rows(engine, WORLDS[body.situation].rows)
    tools = McpTools(SupportTools(engine, "acc_1"))
    with chats_lock:
        chats[cid] = Chat(cid, AGENTS[body.version](llm, tools), engine, tools)
        old = [chats.popitem(last=False)[1] for _ in range(len(chats) - MAX_CHATS)]
    for c in old:
        c.tools.close()
        drop_session(c.engine, DB_URL, c.id)
    return {"id": cid, "account": _account(engine)}


@app.post("/api/chats/{cid}/messages")
def send(cid: str, body: Message) -> dict:
    chat = chats.get(cid)
    if not chat:
        raise HTTPException(404, "That chat is gone. Start a new one.")
    with chat.lock:
        try:
            turn = chat.agent.reply(body.text)
        except LLMError as e:
            raise HTTPException(502, "The model did not answer. Check AGENT_BASE_URL, AGENT_MODEL and the key.") from e
        return {**turn.model_dump(), "account": _account(chat.engine)}


ui = ROOT / "ui" / "dist"
if ui.exists():
    app.mount("/", StaticFiles(directory=ui, html=True), name="ui")
