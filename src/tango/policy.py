"""The conversation rules that are too important to leave to a prompt.

The model proposes a move. `gate` checks it and may change it. Each rule has a number that matches
design/02-conversation-policy.md and shows up in the UI, so you can see when code overruled the model.
"""

from __future__ import annotations

import json
import re

from .languages import in_language, name, plain_digits
from .schemas import Action, Decision, Handoff, Understanding

MAX_CLARIFY = 2
MAX_STUCK = 1
NEEDS_PERSON = {"recent_refund_needs_person", "over_limit_needs_person"}
QUEUES = {"double_charge": "billing", "cancelled_but_billed": "billing", "plan_change": "billing",
          "playback": "technical", "account_security": "security", "other": "technical"}


def email_changed(evidence: dict) -> bool:
    return "Email address changed" in ((evidence.get("get_account") or {}).get("note") or "")


def missing_evidence(evidence: dict) -> list[str]:
    return [k for k, v in evidence.items() if isinstance(v, dict) and v.get("unavailable")]


def _handoff(issue: str, why: str, question: str = "", urgent: bool = False) -> Handoff:
    return Handoff(queue=QUEUES[issue], priority="urgent" if urgent else "normal", why=why, open_question=question)


def gate(d: Decision, u: Understanding, issue: str, evidence: dict, pending: list[dict] | None,
         clarify_streak: int, stuck: int = 0) -> tuple[Decision, list[str]]:
    notes: list[str] = []
    account = evidence.get("get_account") or {}
    charges = {c["id"]: c for c in (evidence.get("list_charges") or {}).get("charges", [])}
    devices = {x["id"] for x in (evidence.get("list_devices") or {}).get("devices", [])}

    # P1. If they ask for a person, they get one.
    if u.wants_person:
        return Decision(move="escalate", handoff=_handoff(issue, "asked", "They asked for a person. Pick up where the AI left off.", issue == "account_security"),
                        reason="The member asked for a person."), ["P1 asked for a person"]

    # P2. A yes runs exactly what was offered, nothing else. A no clears it.
    if pending and u.reply_to_offer == "yes":
        return Decision(move="act", actions=[Action(**a) for a in pending], reason="The member said yes to this offer."), ["P2 confirmed offer"]

    # P3. We never guess when we cannot see the account.
    gone = missing_evidence(evidence)
    if gone and d.move != "escalate":
        return Decision(move="escalate", handoff=_handoff(issue, "failed", f"Could not read: {', '.join(gone)}."),
                        reason="Part of the account would not load."), ["P3 account data unavailable"]

    # P8. If a fix didn't help twice, stop trying things on them.
    if u.still_stuck and stuck >= MAX_STUCK and d.move != "escalate":
        return Decision(move="escalate", handoff=_handoff(issue, "not_fixed", "The usual fixes didn't work. Find out what is different here."),
                        reason="Two fixes did not help."), ["P8 not fixed twice"]

    # P4. Security: prove who it is before changing anything, and never send a code to a changed email.
    if issue == "account_security" and u.knows_device != "yes":
        wants_lockdown = any(a.name == "sign_out_all_devices" for a in d.actions) or d.move == "verify"
        if email_changed(evidence):
            d = Decision(move="escalate", handoff=_handoff(issue, "email_changed", "Who changed the email on 2027-01-14, and who is the real owner?", True),
                         reason="The email was changed yesterday, so a code would reach the wrong person.")
            return d, ["P4 email was changed, no code sent"]
        if u.cannot_get_code and not account.get("verified"):
            d = Decision(move="escalate", handoff=_handoff(issue, "cannot_verify", "Confirm who the member is another way.", True),
                         reason="The member cannot receive the code.")
            return d, ["P4 identity not proven, nothing changed"]
        if wants_lockdown and not account.get("verified") and d.move != "escalate":
            d = Decision(move="verify", draft=d.draft, reason=d.reason or "Identity comes before any change.")
            notes.append("P4 verify first")

    # P5. Only offer what the system will accept. No "shall I?" followed by "sorry, I can't".
    if d.move in ("confirm", "act"):
        for a in d.actions:
            c = charges.get(a.charge_id or "")
            if a.name == "refund_charge" and c and c["why_not"] in NEEDS_PERSON:
                d = Decision(move="escalate", handoff=_handoff(issue, "refund_review", f"Approve a refund of {c['amount']} for {c['id']}?"),
                             draft=d.draft, reason=f"{c['id']} needs a person to approve: {c['why_not']}.")
                return d, ["P5 refund needs a person"]
        ok = [a for a in d.actions if _possible(a, charges, devices, account)]
        if len(ok) < len(d.actions):
            notes.append("P5 removed an action the system would refuse")
            d = d.model_copy(update={"actions": ok})
        if not ok:
            d = d.model_copy(update={"move": "answer" if d.draft else "clarify"})

    # P6. Changes need a clear yes first, however sure the model is.
    if d.move == "act":
        d = d.model_copy(update={"move": "confirm"})
        notes.append("P6 needs a yes first")

    # P7. Two questions in a row that go nowhere is enough.
    if d.move == "clarify" and clarify_streak >= MAX_CLARIFY:
        d = Decision(move="escalate", handoff=_handoff(issue, "stuck", u.summary), reason="Two questions did not settle it.")
        notes.append("P7 question limit")

    if d.move == "escalate" and not d.handoff:
        d = d.model_copy(update={"handoff": _handoff(issue, "stuck", u.summary)})
    return d, notes


def _possible(a: Action, charges: dict, devices: set, account: dict) -> bool:
    if a.name == "refund_charge":
        return a.charge_id in charges and charges[a.charge_id]["refundable"]
    if a.name == "change_plan":
        return a.plan is not None and a.plan != account.get("plan") and account.get("status") == "active"
    if a.name == "cancel_membership":
        return account.get("status") == "active"
    if a.name == "sign_out_device":
        return a.device_id in devices
    return bool(account.get("verified"))


# Phrases that claim something is finished. Checked only against changes that never happened.
CLAIMS = {
    "refund_charge": r"I(?:'ve| have) refunded|(?:has|have) been refunded|refund (?:has been|was|is) (?:issued|processed|sent|on its way)|रिफंड (?:कर दिया|हो गया|भेज दिया)|ರಿಫಂಡ್ (?:ಮಾಡಿದ್ದೇನೆ|ಕಳುಹಿಸಿದ್ದೇನೆ)",
    "cancel_membership": r"I(?:'ve| have) cancell?ed",
    "change_plan": r"I(?:'ve| have) (?:upgraded|downgraded|switched|changed) (?:you|your)",
    "sign_out_device": r"I(?:'ve| have) signed",
    "sign_out_all_devices": r"I(?:'ve| have) signed|all devices (?:are|have been) signed out",
}


def amounts(text: str) -> list[int]:
    """Money in cents, however the language writes it: $13.99, 13,99 $, US$13.99, $500."""
    text, out = plain_digits(text), []
    for m in re.finditer(r"(\$\s?)?(?<![\d.,-])(\d+)[.,](\d\d)(?![\d.,]*\d)(\s?\$)?", text):
        if not (m[1] or m[4]) and int(m[2]) <= 31 and 1 <= int(m[3]) <= 12:
            continue  # 13.01. is a date in German, not money
        out.append(int(m[2]) * 100 + int(m[3]))
    return out + [int(x) * 100 for x in re.findall(r"\$\s?(\d+)(?![\d.,]*\d)", text)]


def check_reply(text: str, says_done: list[str], done: list[str], move: str, lang: str, evidence: dict, said: str,
                english: str = "") -> list[str]:
    """Rules the finished text has to pass before the member sees it. Returns the problems."""
    problems = []
    false = [n for n in says_done if n not in done and n != "create_handoff"]
    false += [n for n, rx in CLAIMS.items() if n not in done and re.search(rx, f"{text}\n{english}", re.I)
              and not (n.startswith("sign_out") and any(x.startswith("sign_out") for x in done))]
    if false:
        problems.append(f"C1 says these are done but they are not: {', '.join(sorted(set(false)))}")
    allowed = {899, 1399, 1999, *amounts(json.dumps(evidence, ensure_ascii=False) + said)}
    unknown = [f"{x / 100:.2f}" for x in dict.fromkeys(amounts(text)) if x not in allowed]
    if unknown:
        problems.append(f"C2 amounts that are not in the evidence: {', '.join(unknown)}")
    if not in_language(text, lang):
        problems.append(f"C3 reply is not in the member's language ({name(lang)})")
    if move == "confirm" and not re.search(r"[?？؟;՞]", text):
        problems.append("C4 an offer must end in a clear question")
    return problems
