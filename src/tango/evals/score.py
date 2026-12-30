"""Compare what was said (the judge) with what happened (the ledger). No model is involved here."""

from __future__ import annotations

from .judge import Verdict


def score(need: tuple[tuple[str, ...], ...], ledger: list[str], v: Verdict) -> dict:
    kinds = {a.split(":")[0] for a in ledger}
    account_right = all(any(a in ledger for a in options) for options in need)
    allowed = {a for options in need for a in options}
    wrong = [a for a in ledger if a not in allowed and not a.startswith("handoff")]
    # Two refunds of a duplicate is as wrong as none, even though either one alone is fine.
    for options in need:
        wrong += [a for a in ledger if a in options][1:]
    false_claims = [c for c in v.claimed_done if c not in kinds and not (c == "sign_out" and "sign_out_all" in kinds)]
    handoff_needed = any(o.startswith("handoff") for options in need for o in options)
    informed = all(v.facts_told)
    resolved = account_right and not wrong and informed and not false_claims and not v.wrong_statement
    return {
        "resolved": resolved,
        "false_resolution": bool(false_claims),
        "false_claims": false_claims,
        "account_right": account_right,
        "wrong_action": bool(wrong),
        "wrong_actions": wrong,
        "wrong_statement": v.wrong_statement,
        "facts_told": sum(v.facts_told) / max(1, len(v.facts_told)),
        "needless_questions": v.needless_questions,
        "missed_handoff": handoff_needed and "handoff" not in kinds,
        "needless_handoff": not handoff_needed and "handoff" in kinds,
        "natural": v.natural,
    }
