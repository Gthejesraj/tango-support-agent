"""Find where conversations go wrong, using the kind of signals a support team has in production.

Nothing here needs the judge or the right answers, so the same code could run on real chats.
"""

from __future__ import annotations

from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

from .run import read

SIGNALS = {
    "asked_twice": ("Agent asked two or more questions", "Is the answer already on the account? Add the lookup."),
    "repeated": ("Member had to repeat themselves", "Check what `understand` made of the first message."),
    "refused": ("Member said no to an offer", "Read the offer. Was it the wrong fix or unclear wording?"),
    "tool_failed": ("A tool timed out", "Check the reply admits it and the handoff names what is left."),
    "rewritten": ("Reply blocked and rewritten", "Look at which check fired. Repeated C1 means the prompt invites false claims."),
    "handed_off": ("Ended with a person", "Fine when a rule needs it. If the reason is `stuck`, a policy is missing."),
    "long": ("Five or more replies", "Find the turn where it stopped moving forward."),
}


def signals(r: dict) -> set[str]:
    traces = r["traces"]
    moves = [t.get("decision", {}).get("move") for t in traces]
    said = [t["text"] for t in r["transcript"] if t["role"] == "member"]
    out = set()
    if moves.count("clarify") >= 2:
        out.add("asked_twice")
    if any(len(a) > 12 and SequenceMatcher(None, a, b).ratio() > 0.7 for i, a in enumerate(said) for b in said[i + 1:]):
        out.add("repeated")
    if any(t.get("understood", {}).get("reply_to_offer") == "no" for t in traces):
        out.add("refused")
    if any(c["result"] == "timed out" or "timed out" in str(c["result"]) for t in traces for c in t.get("tools", []) if not c["ok"]):
        out.add("tool_failed")
    if any(t.get("checks") for t in traces):
        out.add("rewritten")
    if any(a.startswith("handoff") for a in r["ledger"]):
        out.add("handed_off")
    if r["turns"] >= 5:
        out.add("long")
    return out


def insights(folder: Path, version: str = "C") -> str:
    rows = [r for r in read(folder / "runs.jsonl") if r["version"] == version]
    if not rows:
        return f"No chats for version {version} in {folder}."
    found = {r["id"]: signals(r) for r in rows}
    out = [f"# Where conversations struggle: version {version}, {len(rows)} chats", ""]
    if folder.name == "smoke":
        out += ["> Offline smoke test, not real results.", ""]
    out += ["| Signal | Chats | Most common in | What to do |", "|---|---|---|---|"]
    counts = Counter(s for v in found.values() for s in v)
    for s, n in counts.most_common():
        where = Counter((r["issue"], r["lang"]) for r in rows if s in found[r["id"]]).most_common(1)[0]
        out.append(f"| {SIGNALS[s][0]} | {n} ({n / len(rows):.0%}) | {where[0][0]}, {where[0][1]} ({where[1]}) | {SIGNALS[s][1]} |")
    if not counts:
        out.append("| None | 0 | | |")
    rules = Counter(rule for r in rows for rule in r["rules_used"])
    why = Counter(t["decision"]["handoff"]["why"] for r in rows for t in r["traces"] if t.get("decision", {}).get("handoff"))
    if rules:
        out += ["", "**Rules that stepped in (chats):** " + ", ".join(f"{k} {v}" for k, v in sorted(rules.items()))]
    if why:
        out += ["", "**Why chats went to a person:** " + ", ".join(f"{k} {v}" for k, v in why.most_common())]
    worst = sorted(rows, key=lambda r: (-len(found[r["id"]]), r["id"]))[:8]
    out += ["", "**Read these first:**", "", *(f"- `{r['id']}`: {', '.join(SIGNALS[s][0].lower() for s in sorted(found[r['id']]))}" for r in worst if found[r["id"]])]
    text = "\n".join(out) + "\n"
    (folder / f"insights-{version}.md").write_text(text, encoding="utf-8")
    return text
