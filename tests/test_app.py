import os

import pytest
from fastapi.testclient import TestClient

from streamco.db import drop_session, ledger_actions, load_rows, session_engine
from streamco.mcp_server import McpTools
from streamco.offline import OfflineLLM
from streamco.tools import SupportTools, ToolError
from streamco.translate import Translation
from streamco.worlds import WORLDS

PG = os.getenv("TEST_POSTGRES_URL")


def test_tools_over_mcp(world):
    t = McpTools(world("true_duplicate"))
    assert len(t.call("list_charges")["charges"]) == 2
    with pytest.raises(ToolError) as e:
        t.call("refund_charge", {"charge_id": "nope"})
    assert e.value.code == "not_found"
    assert t.call("refund_charge", {"charge_id": "ch_2"})["amount"] == "$13.99"
    t.close()


class Translator(OfflineLLM):
    """Offline agent, plus a translator with a few known lines."""

    LINES = {("ಎರಡು ಬಾರಿ ಹಣ ಕಡಿತವಾಗಿದೆ", "English"): "Money was taken twice", ("I refunded $13.99.", "Kannada"): "$13.99 ರಿಫಂಡ್ ಮಾಡಿದ್ದೇನೆ."}

    def _translate(self, p):
        return Translation(text=self.LINES.get((p["text"], p["to"]), "I refunded $13.99." if p["to"] == "English" else "ಸರಿ"))


def test_person_takes_over_and_each_side_reads_their_own_language(monkeypatch):
    from streamco import api
    monkeypatch.setattr(api, "llm", Translator())
    monkeypatch.setattr(api, "OfflineLLM", type("NotThis", (), {}))
    c = TestClient(api.app)
    cid = c.post("/api/chats", json={"situation": "duplicate_over_limit"}).json()["id"]
    assert c.post(f"/api/chats/{cid}/desk", json={"text": "hi"}).status_code == 409
    r = c.post(f"/api/chats/{cid}/messages", json={"text": "ಎರಡು ಬಾರಿ ಹಣ ಕಡಿತವಾಗಿದೆ"}).json()
    assert r["owner"] == "waiting" and r["language"] == "kn" and r["member_seen"]["text"] == "Money was taken twice"
    c.post(f"/api/chats/{cid}/owner", json={"owner": "person"})
    r = c.post(f"/api/chats/{cid}/desk", json={"text": "I refunded $13.99."}).json()
    assert "ರಿಫಂಡ್" in r["text"] and r["reads_back"] == "I refunded $13.99." and r["problems"] == []
    r = c.post(f"/api/chats/{cid}/messages", json={"text": "ಸರಿ"}).json()
    assert r["reply"] is None and r["owner"] == "person"  # the agent stays quiet
    c.post(f"/api/chats/{cid}/owner", json={"owner": "ai"})
    assert c.post(f"/api/chats/{cid}/messages", json={"text": "ಧನ್ಯವಾದ"}).json()["reply"]["text"]


def test_web_chat(monkeypatch):
    monkeypatch.delenv("AGENT_BASE_URL", raising=False)
    from streamco import api
    c = TestClient(api.app)
    assert len(c.get("/api/info").json()["situations"]) == 20
    a, b = (c.post("/api/chats", json={"situation": "true_duplicate"}).json()["id"] for _ in range(2))
    c.post(f"/api/chats/{a}/messages", json={"text": "charged twice"})
    r = c.post(f"/api/chats/{a}/messages", json={"text": "yes"}).json()
    assert r["account"]["ledger"] == ["refund:ch_2"] and r["owner"] == "ai"
    r = c.post(f"/api/chats/{b}/messages", json={"text": "charged twice"}).json()
    assert r["account"]["ledger"] == []  # chats never share an account
    assert c.post("/api/chats/none/messages", json={"text": "hi"}).status_code == 404
    assert c.post("/api/chats", json={"situation": "nope"}).status_code == 404


@pytest.mark.skipif(not PG, reason="set TEST_POSTGRES_URL to run")
def test_postgres_sessions_are_separate():
    one, two = (session_engine(PG, f"test{i}") for i in range(2))
    try:
        for e in (one, two):
            load_rows(e, WORLDS["true_duplicate"].rows)
        SupportTools(one, "acc_1").call("refund_charge", {"charge_id": "ch_1"})
        assert ledger_actions(one, "acc_1") == ["refund:ch_1"] and ledger_actions(two, "acc_1") == []
    finally:
        drop_session(one, PG, "test0")
        drop_session(two, PG, "test1")
