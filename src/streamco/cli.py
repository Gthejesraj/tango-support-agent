from __future__ import annotations

import argparse
from pathlib import Path


def main() -> None:
    p = argparse.ArgumentParser(prog="streamco", description="StreamCo support agent")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve", help="run the web app")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    c = sub.add_parser("chat", help="chat in the terminal")
    c.add_argument("situation", nargs="?", default="true_duplicate")
    c.add_argument("--version", default="C", choices="ABC")
    e = sub.add_parser("eval", help="run the A/B/C evals")
    e.add_argument("--versions", default="ABC")
    e.add_argument("--langs", default="en,hi,kn")
    e.add_argument("--limit", type=int, default=0, help="only this many scenarios per version")
    e.add_argument("--workers", type=int, default=4)
    e.add_argument("--out", type=Path)
    i = sub.add_parser("insights", help="find where conversations struggle")
    i.add_argument("folder", type=Path)
    i.add_argument("--version", default="C", choices="ABC")
    for name, text in (("report", "rebuild a report"), ("label", "make a blind sheet to label by hand"), ("agree", "compare your labels with the judge")):
        sub.add_parser(name, help=text).add_argument("folder", type=Path)
    sub.add_parser("mcp", help="serve the support tools over MCP (stdio)")
    a = p.parse_args()

    if a.cmd == "serve":
        import uvicorn
        uvicorn.run("streamco.api:app", host=a.host, port=a.port)
    elif a.cmd == "chat":
        _chat(a.situation, a.version)
    elif a.cmd == "eval":
        from .evals.report import report
        from .evals.run import run
        print(report(run(a.versions, tuple(a.langs.split(",")), a.limit, a.workers, a.out)))
    elif a.cmd == "insights":
        from .evals.insights import insights
        print(insights(a.folder, a.version))
    elif a.cmd == "mcp":
        from .mcp_server import main as serve
        serve()
    else:
        from .evals import report as r
        print({"report": r.report, "label": r.make_label_sheet, "agree": r.agreement}[a.cmd](a.folder))


def _chat(situation: str, version: str) -> None:
    from .db import ledger_actions, load_rows, make_engine
    from .evals.run import AGENTS
    from .llm import from_env
    from .tools import SupportTools
    from .worlds import WORLDS

    engine, llm = make_engine(), from_env()
    load_rows(engine, WORLDS[situation].rows)
    agent = AGENTS[version](llm, SupportTools(engine, "acc_1"))
    print(f"{WORLDS[situation].title}. Model: {llm.name}. Ctrl+C to stop.")
    try:
        while True:
            t = agent.reply(input("you      > "))
            print(f"streamco > {t.text}\n           changed so far: {ledger_actions(engine, 'acc_1') or 'nothing'}")
            if t.ended:
                break
    except (KeyboardInterrupt, EOFError):
        print()
