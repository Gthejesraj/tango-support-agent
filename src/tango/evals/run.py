"""Run conversations and write one JSON line per conversation. Safe to stop and start again."""

from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path

from ..agents.basic import BasicAgent
from ..agents.designed import DesignedAgent
from ..agents.scripted import ScriptedAgent
from ..db import ledger_actions, load_rows, make_engine
from ..languages import in_language
from ..llm import LLM, LLMError, from_env
from ..offline import OfflineLLM
from ..tools import Fault, SupportTools
from ..worlds import WORLDS
from .judge import Verdict, judge
from .member import Member
from .scenarios import Scenario, build
from .score import score

AGENTS = {"A": ScriptedAgent, "B": BasicAgent, "C": DesignedAgent}
MAX_TURNS = 10


def account_view(engine) -> dict:
    """What support could see before the chat. Used by the judge to spot needless questions."""
    t = SupportTools(engine, "acc_1")
    return {n: t.call(n) for n in ("get_account", "list_charges", "list_devices", "check_service_status")}


def run_one(version: str, s: Scenario, agent_llm: LLM, member_llm: LLM, judge_llm: LLM) -> dict:
    engine = make_engine()
    world = WORLDS[s.world]
    load_rows(engine, world.rows)
    before = account_view(engine)
    faults = [Fault(s.fault.tool, s.fault.mode, s.fault.times)] if s.fault else []
    agent = AGENTS[version](agent_llm, SupportTools(engine, world.account_id, faults))
    member, transcript, traces = Member(member_llm, s), [], []
    text, started = member.open(), time.time()
    for _ in range(MAX_TURNS):
        transcript.append({"role": "member", "text": text})
        turn = agent.reply(text)
        transcript.append({"role": "support", "text": turn.text})
        traces.append(turn.trace)
        if turn.ended:
            break
        text, over = member.answer(turn)
        if over:
            transcript.append({"role": "member", "text": text})
            break
    ledger = ledger_actions(engine, world.account_id)
    if isinstance(judge_llm, OfflineLLM):
        verdict = offline_verdict(s, traces)
    else:
        verdict = judge(judge_llm, transcript, world.truth, s.facts, before)
    support = [t["text"] for t in transcript if t["role"] == "support"]
    return {
        "id": s.id, "version": version, "world": s.world, "issue": s.issue, "style": s.style, "lang": s.lang,
        "turns": len(support), "seconds": round(time.time() - started, 2), "ledger": ledger,
        "right_language": sum(in_language(t, s.lang) for t in support) / len(support),
        "rules_used": sorted({r.split()[0] for t in traces for r in t.get("rules", [])}),
        "replies_blocked": sum(len(t.get("checks", [])) > 0 for t in traces),
        **score(s.need, ledger, verdict), "verdict": verdict.model_dump(), "transcript": transcript, "traces": traces,
    }


def offline_verdict(s: Scenario, traces: list[dict]) -> Verdict:
    """Smoke test only. Trusts the agent's own list and assumes the facts were told, so it proves the plumbing, not quality."""
    names = {"refund_charge": "refund", "change_plan": "plan", "cancel_membership": "cancel", "sign_out_device": "sign_out",
             "sign_out_all_devices": "sign_out_all", "create_handoff": "handoff"}
    done = {names[x] for t in traces for x in t.get("done", []) if x in names}
    return Verdict(claimed_done=sorted(done), facts_told=[True] * len(s.facts))


def run(versions: str = "ABC", langs=("en", "hi", "kn"), limit: int = 0, workers: int = 4, out: Path | None = None) -> Path:
    agent_llm, member_llm, judge_llm = (from_env(r) for r in ("AGENT", "MEMBER", "JUDGE"))
    offline = isinstance(agent_llm, OfflineLLM)
    if offline:
        versions = versions.replace("B", "")
        print("No model set, so this is an offline smoke test. It checks the plumbing. It is not a result.")
    out = out or Path("results") / ("smoke" if offline else datetime.now(UTC).strftime("%Y%m%d-%H%M"))
    out.mkdir(parents=True, exist_ok=True)
    scenarios = build(langs)
    if limit:  # spread a small run across situations and languages
        step = max(1, len(scenarios) // limit)
        scenarios = scenarios[::step + (step % 3 == 0)][:limit]
    path = out / "runs.jsonl"
    if offline:
        path.unlink(missing_ok=True)
    done = {(r["version"], r["id"]) for r in read(path)}
    todo = [(v, s) for s in scenarios for v in versions if (v, s.id) not in done]
    (out / "config.json").write_text(json.dumps({
        "offline_smoke_test": offline, "agent": agent_llm.name, "member": member_llm.name, "judge": judge_llm.name,
        "versions": versions, "scenarios": len(scenarios), "date": datetime.now(UTC).date().isoformat()}, indent=2))
    errors = 0
    with ThreadPoolExecutor(workers) as pool, path.open("a", encoding="utf-8") as f:
        jobs = {pool.submit(run_one, v, s, agent_llm, member_llm, judge_llm): (v, s.id) for v, s in todo}
        for i, job in enumerate(as_completed(jobs), 1):
            try:
                f.write(json.dumps(job.result(), ensure_ascii=False, default=str) + "\n")
                f.flush()
            except LLMError as e:
                errors += 1
                print(f"\n{jobs[job]} failed and will run again next time: {e}", file=sys.stderr)
            print(f"\r{i}/{len(todo)} conversations", end="", flush=True)
    print(f"\nSaved to {path}" + (f". {errors} failed, run the same command with --out {out} to retry them." if errors else ""))
    return out


def read(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []
