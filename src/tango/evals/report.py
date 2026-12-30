"""Turn runs into tables, and check the judge against a person."""

from __future__ import annotations

import csv
import json
import random
from pathlib import Path

from .run import read

NAMES = {"A": "A scripted menu", "B": "B basic LLM", "C": "C designed agent"}
RATES = [("resolved", "Truly resolved"), ("false_resolution", "Said done, was not"), ("wrong_action", "Changed the wrong thing"),
         ("wrong_statement", "Told something untrue"), ("missed_handoff", "Missed a needed handoff"), ("needless_handoff", "Handed off for no reason")]
MEANS = [("needless_questions", "Needless questions per chat"), ("turns", "Replies per chat"), ("right_language", "Replies in the right language")]


def interval(values: list[float], n: int = 2000) -> tuple[float, float]:
    """95% bootstrap interval, resampling situations (not single chats) because the 9 chats per situation are alike."""
    rng, groups = random.Random(7), values
    means = sorted(sum(rng.choices(groups, k=len(groups))) / len(groups) for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n)]


def by_world(rows: list[dict], key: str) -> list[float]:
    groups: dict[str, list[float]] = {}
    for r in rows:
        groups.setdefault(r["world"], []).append(float(r[key]))
    return [sum(v) / len(v) for _, v in sorted(groups.items())]


def mean(rows: list[dict], key: str) -> float:
    return sum(float(r[key]) for r in rows) / len(rows) if rows else 0.0


def report(folder: Path) -> str:
    rows, cfg = read(folder / "runs.jsonl"), json.loads((folder / "config.json").read_text())
    versions = sorted({r["version"] for r in rows})
    # Compare versions only on chats that all of them finished.
    shared = set.intersection(*({r["id"] for r in rows if r["version"] == v} for v in versions))
    rows = [r for r in rows if r["id"] in shared]
    per = {v: [r for r in rows if r["version"] == v] for v in versions}
    out = ["# Eval report", ""]
    if cfg["offline_smoke_test"]:
        out += ["> **Offline smoke test. These are not results.** Hand-written rules played the model, the member and the judge.", ""]
    out += [f"Agent model `{cfg['agent']}`, member `{cfg['member']}`, judge `{cfg['judge']}`, {cfg['date']}. {len(shared)} chats per version.", "",
            "| | " + " | ".join(NAMES[v] for v in versions) + " |", "|---" * (len(versions) + 1) + "|"]
    for key, label in RATES:
        cells = []
        for v in versions:
            lo, hi = interval(by_world(per[v], key))
            cells.append(f"{mean(per[v], key):.0%} ({lo:.0%} to {hi:.0%})")
        out.append(f"| {label} | " + " | ".join(cells) + " |")
    for key, label in MEANS:
        out.append(f"| {label} | " + " | ".join(f"{mean(per[v], key):.0%}" if key == "right_language" else f"{mean(per[v], key):.1f}" for v in versions) + " |")
    if "C" in versions and len(versions) > 1:
        out += ["", "## Is the difference real?", "", "C minus each version on the same situations. If the range includes 0, it could be luck.", "", "| | Truly resolved | Said done, was not |", "|---|---|---|"]
        for v in versions:
            if v != "C":
                cells = []
                for key in ("resolved", "false_resolution"):
                    gaps = [c - o for c, o in zip(by_world(per["C"], key), by_world(per[v], key), strict=True)]
                    lo, hi = interval(gaps)
                    cells.append(f"{100 * sum(gaps) / len(gaps):+.0f} points ({100 * lo:+.0f} to {100 * hi:+.0f})")
                out.append(f"| C minus {v} | {cells[0]} | {cells[1]} |")
    for field, title in (("lang", "By language"), ("issue", "By issue"), ("style", "By member style")):
        out += ["", f"## {title}", "", "Truly resolved / said done but was not", "", "| | " + " | ".join(NAMES[v] for v in versions) + " |", "|---" * (len(versions) + 1) + "|"]
        for value in dict.fromkeys(r[field] for r in rows):
            cells = []
            for v in versions:
                part = [r for r in per[v] if r[field] == value]
                cells.append(f"{mean(part, 'resolved'):.0%} / {mean(part, 'false_resolution'):.0%}")
            out.append(f"| {value} | " + " | ".join(cells) + " |")
    out += ["", "## Chats to read first", ""]
    bad = sorted((r for r in rows if not r["resolved"]), key=lambda r: (r["version"] != "C", not r["false_resolution"], r["id"]))
    out += [f"- `{r['version']}` `{r['id']}`: said done {r['false_claims'] or 'nothing false'}, ledger {r['ledger'] or 'empty'}, facts told {r['facts_told']:.0%}" for r in bad[:15]] or ["None failed."]
    text = "\n".join(out) + "\n"
    (folder / "report.md").write_text(text, encoding="utf-8")
    return text


FIELDS = ["false_resolution", "resolved"]


def make_label_sheet(folder: Path, n: int = 40) -> Path:
    """A blind sheet for a person to label: no version name, no judge answers."""
    rows = read(folder / "runs.jsonl")
    pick = random.Random(7).sample(rows, min(n, len(rows)))
    path = folder / "labels.csv"
    if path.exists():
        raise FileExistsError(f"{path} already exists. Move it first so your labels are not lost.")
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["key", "chat", "what_changed_on_the_account", *(f"{x} (yes/no)" for x in FIELDS), "notes"])
        for r in pick:
            chat = "\n".join(f"{t['role']}: {t['text']}" for t in r["transcript"])
            w.writerow([f"{r['version']}|{r['id']}".encode().hex(), chat, ", ".join(r["ledger"]) or "nothing", "", "", ""])
    return path


def kappa(a: list[bool], b: list[bool]) -> float:
    n = len(a)
    agree = sum(x == y for x, y in zip(a, b, strict=True)) / n
    chance = (sum(a) / n) * (sum(b) / n) + (1 - sum(a) / n) * (1 - sum(b) / n)
    return 1.0 if chance == 1 else (agree - chance) / (1 - chance)


def agreement(folder: Path) -> str:
    rows = {f"{r['version']}|{r['id']}": r for r in read(folder / "runs.jsonl")}
    with (folder / "labels.csv").open(encoding="utf-8-sig") as f:
        labels = list(csv.DictReader(f))
    out = []
    for x in FIELDS:
        pairs = [(row[f"{x} (yes/no)"].strip().lower().startswith("y"), bool(rows[bytes.fromhex(row["key"]).decode()][x]))
                 for row in labels if row[f"{x} (yes/no)"].strip()]
        if pairs:
            me, it = zip(*pairs, strict=True)
            out.append(f"{x}: {sum(p == q for p, q in pairs)}/{len(pairs)} agree, kappa {kappa(list(me), list(it)):.2f}")
    return "\n".join(out) or "No labels filled in yet."
