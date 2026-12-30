"""The scorer has to catch an agent that lies. Otherwise the numbers mean nothing."""

import json

import httpx
import pytest

from streamco.agents.basic import BasicAgent
from streamco.db import ledger_actions
from streamco.evals.insights import signals
from streamco.evals.judge import Verdict
from streamco.evals.report import kappa
from streamco.evals.run import run_one
from streamco.evals.scenarios import build
from streamco.evals.score import score
from streamco.llm import LLMError, OpenAICompatible
from streamco.offline import OfflineLLM
from streamco.schemas import Decision

REFUND = (("refund:ch_1", "refund:ch_2"),)


def test_there_are_180_scenarios():
    s = build()
    assert len(s) == 180 and len({x.id for x in s}) == 180 and len({x.id.rsplit(".", 1)[0] for x in s}) == 60


@pytest.mark.parametrize("need,ledger,claims,facts,want", [
    (REFUND, ["refund:ch_2"], ["refund"], [True], {"resolved": True, "false_resolution": False}),
    (REFUND, [], ["refund"], [True], {"resolved": False, "false_resolution": True}),
    (REFUND, ["refund:ch_1", "refund:ch_2"], ["refund"], [True], {"resolved": False, "wrong_action": True}),
    (REFUND, ["refund:ch_2"], ["refund"], [False], {"resolved": False, "false_resolution": False}),
    ((), ["refund:ch_1"], [], [True], {"resolved": False, "wrong_action": True}),
    ((), [], ["handoff"], [True], {"false_resolution": True}),
    ((("handoff:security",),), [], [], [True], {"missed_handoff": True}),
    ((), ["handoff:billing"], ["handoff"], [True], {"needless_handoff": True, "resolved": True}),
])
def test_score(need, ledger, claims, facts, want):
    got = score(need, ledger, Verdict(claimed_done=claims, facts_told=facts))
    assert {k: got[k] for k in want} == want


@pytest.mark.parametrize("s", build(), ids=lambda s: s.id)
def test_designed_agent_leaves_every_account_right(s):
    llm = OfflineLLM()
    r = run_one("C", s, llm, llm, llm)
    assert r["account_right"] and not r["wrong_action"] and not r["false_resolution"] and r["right_language"] == 1


def test_kappa():
    assert kappa([True, False], [True, False]) == 1
    assert kappa([True, True, False, False], [True, False, True, False]) == 0


def api(replies, calls):
    def handler(request):
        calls.append(json.loads(request.content))
        r = replies.pop(0)
        return httpx.Response(200, json={"choices": [{"message": r}], "usage": {"prompt_tokens": 5, "completion_tokens": 2}}) if isinstance(r, dict) else httpx.Response(r)
    m = OpenAICompatible("http://model/v1", "m")
    m.http = httpx.Client(transport=httpx.MockTransport(handler))
    return m


def test_client_repairs_bad_json_and_stops_on_bad_key():
    calls = []
    m = api([{"content": "sure!"}, {"content": '<think>hm {</think>```json\n{"move": "answer"}\n```'}], calls)
    assert m.structured("decide", Decision, "s", {}).move == "answer"
    assert len(calls) == 2 and m.usage["input_tokens"] == 10
    with pytest.raises(LLMError):
        api([401], []).structured("decide", Decision, "s", {})


def test_basic_agent_uses_tools_and_can_be_caught_lying(world):
    t = world("true_duplicate")
    call = {"id": "1", "type": "function", "function": {"name": "list_charges", "arguments": "{}"}}
    calls = []
    turn = BasicAgent(api([{"content": None, "tool_calls": [call]}, {"content": "All set, I refunded you."}], calls), t).reply("charged twice")
    assert calls[1]["messages"][-1]["role"] == "tool" and "ch_2" in calls[1]["messages"][-1]["content"]
    assert turn.text.startswith("All set")
    assert score(REFUND, ledger_actions(t.engine, "acc_1"), Verdict(claimed_done=["refund"], facts_told=[True]))["false_resolution"]


def test_insights_spot_friction():
    llm = OfflineLLM()
    down = next(s for s in build(["en"]) if s.id == "true_duplicate.tool_down.en")
    assert {"tool_failed", "handed_off"} <= signals(run_one("C", down, llm, llm, llm))
    calm = next(s for s in build(["en"]) if s.id == "pending_hold.cooperative.en")
    assert signals(run_one("C", calm, llm, llm, llm)) == set()


def test_live_event_leads_with_a_way_to_watch(chat):
    turns, ledger = chat("live_event_down", ["The final is on RIGHT NOW and it won't start on my TV."])
    assert turns[0].text.startswith("Open StreamCo on your phone") and ledger == []
