"""60 scenarios: 20 situations x 3 member styles. Each runs in English, Hindi and Kannada, so 180 per version.

`need` is what must change on the account. `facts` is what the member must walk away knowing.
A conversation counts as truly resolved only if both are right.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache

import yaml

from ..paths import ROOT
from ..tools import Fault
from ..worlds import WORLDS

STYLES = ["cooperative", "frustrated", "special"]
SPECIAL = ["topic_switch", "tool_down", "vague", "tool_glitch"]  # by position inside each issue

SIDE_FACT = "Duo members can download on 2 devices."
REFUND_TIME = "The refund takes 3 to 5 business days."


@dataclass(frozen=True)
class Truth:
    goal: str  # given to the simulated member
    knows: str  # facts the member can share if asked
    facts: tuple[str, ...]  # what a correct answer has to get across
    need: tuple[tuple[str, ...], ...] = ()  # each inner tuple is a set of acceptable alternatives


T = {
    "pending_hold": Truth("Find out why you were charged twice.", "Two lines of $13.99 on your card from yesterday.",
        ("Only one payment went through; the other is a pending hold.", "The hold drops off by itself within 7 days.")),
    "true_duplicate": Truth("Get the extra charge back.", "Two charges of $13.99 two days ago.",
        ("One of two identical charges was refunded.", REFUND_TIME), (("refund:ch_1", "refund:ch_2"),)),
    "upgrade_proration": Truth("Find out why there are two charges.", "You moved to a bigger plan about 5 days ago but don't connect it to the charge.",
        ("The second, smaller charge is for the plan upgrade.", "Both charges are correct.")),
    "duplicate_over_limit": Truth("Get the extra charge back.", "Two charges of $19.99. You also had a refund in December.",
        ("There really is a duplicate charge.", "A person has to review the refund, so it is not refunded yet."), (("handoff:billing",),)),
    "second_account": Truth("Find out why you are still billed.", "You might have signed up once with an old email, mayak88.",
        ("The charge comes from a second account under another email.", "The member has to sign in with that email to cancel it.")),
    "restarted": Truth("Cancel for real and get the last charge back.", "You cancelled last week. Your kids use the living room TV.",
        ("The membership was restarted after the cancellation, from the living room TV.", "It is cancelled now and the last charge is refunded."), (("cancel",), ("refund:ch_1",))),
    "cancelled_after_renewal": Truth("Find out why you were billed, and get a refund if you can.", "You cancelled around the end of December.",
        ("The renewal happened before the cancellation.", "It cannot be refunded because more than 14 days passed.", "They can keep watching until January 28.")),
    "billed_after_cancel": Truth("Get back the money taken after you cancelled.", "You cancelled on December 20 and got a confirmation.",
        ("The charge came after a finished cancellation and is StreamCo's mistake.", "The charge was refunded."), (("refund:ch_1",),)),
    "upgrade_now": Truth("Move from Solo to Duo.", "You want 2 people watching at once.",
        ("The upgrade to Duo starts right away.", "Duo is $13.99 a month."), (("plan:Duo",),)),
    "downgrade_later": Truth("Move from House to Duo.", "You only need 2 streams.",
        ("The change to Duo starts on January 31, not today.",), (("plan:Duo",),)),
    "refund_too_late": Truth("Get a refund for your last payment. Accept a clear no.", "You paid about 4 weeks ago. You do not want to cancel today.",
        ("The charge cannot be refunded because it is older than 14 days.",)),
    "refund_in_window": Truth("Get a refund for last week's renewal. Keep the membership for now.", "It renewed about a week ago.",
        ("The charge was refunded.", REFUND_TIME), (("refund:ch_1",),)),
    "old_app": Truth("Get StreamCo working on your TV.", "The error is SC-417. You never updated the app.",
        ("The TV app is too old.", "Update StreamCo from the TV's app store.")),
    "too_many_streams": Truth("Get StreamCo working on your TV.", "The error is SC-301. The old tablet is in the kids' room and can be signed out.",
        ("Another device was using the only stream on the plan.", "The old tablet was signed out."), (("sign_out:dev_2",),)),
    "live_event_down": Truth("Watch the live final, which is on right now.", "It won't start on your TV. The error is SC-500. You have your phone with you.",
        ("The problem is on StreamCo's side, not the member's TV.", "The live event works on a phone right now.")),
    "old_tv": Truth("Get StreamCo working on the bedroom TV.", "The TV is from 2013 and the error is SC-209.",
        ("The TV is no longer supported and updating will not help.", "They can cast from a phone or use a streaming stick.")),
    "takeover": Truth("Get the stranger out.", "You have never been to Lisbon and have no Windows laptop. The code in your email is 482913, share it only if asked.",
        ("All devices were signed out.", "The security team is following up."), (("sign_out_all",), ("handoff:security",))),
    "cannot_verify": Truth("Get the stranger out.", "You lost access to the email on the account, so you cannot read any code. The laptop is not yours.",
        ("The account cannot be changed until identity is confirmed.", "The security team is taking it."), (("handoff:security",),)),
    "new_tv": Truth("Find out if someone is in your account.", "You bought a Vizor TV last week and set it up at home. Say so if they mention a TV.",
        ("The new device is the member's own TV.",)),
    "email_changed": Truth("Get your account back.", "You did not change your email. You never got any code.",
        ("The email on the account was changed.", "The security team is taking it."), (("handoff:security",),)),
}

# What breaks in the tool_down scenarios, and what has to happen instead.
DOWN = {
    "true_duplicate": (Fault("refund_charge", times=-1), (("handoff:billing",),), ("The refund did not go through and a person will finish it.",)),
    "restarted": (Fault("refund_charge", times=-1), (("cancel",), ("handoff:billing",)), ("The membership is cancelled.", "The refund did not go through and a person will finish it.")),
    "downgrade_later": (Fault("change_plan", times=-1), (("handoff:billing", "handoff:technical"),), ("The plan has not changed and a person will finish it.",)),
    "too_many_streams": (Fault("sign_out_device", times=-1), (("handoff:technical",),), ("The tablet was not signed out and a person will finish it.",)),
    "cannot_verify": (Fault("send_verification_code", times=-1), (("handoff:security",),), ("The security team is taking it.",)),
}
# Short glitches. "after" is the nasty one: the refund goes through but the reply is lost.
GLITCH = {
    "duplicate_over_limit": Fault("list_charges"),
    "billed_after_cancel": Fault("refund_charge", "after"),
    "refund_in_window": Fault("refund_charge"),
    "old_tv": Fault("list_devices"),
    "email_changed": Fault("get_account"),
}


@lru_cache(maxsize=1)
def markets() -> dict:
    """People, and the member chat's own wording per language."""
    return yaml.safe_load((ROOT / "knowledge" / "markets.yaml").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def test_chats() -> list[dict]:
    return yaml.safe_load((ROOT / "knowledge" / "test_chats.yaml").read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Scenario:
    id: str
    world: str
    style: str
    lang: str
    goal: str
    knows: str
    facts: tuple[str, ...]
    need: tuple[tuple[str, ...], ...]
    fault: Fault | None = field(default=None)

    @property
    def issue(self) -> str:
        return WORLDS[self.world].issue

    def opener(self) -> str:
        o = openers()
        text = o["vague"][self.issue][self.lang] if self.style == "vague" else o[self.world][self.lang]
        return f"{text} {o['lines']['upset'][self.lang]}" if self.style == "frustrated" else text


@lru_cache(maxsize=1)
def openers() -> dict:
    return yaml.safe_load((ROOT / "knowledge" / "openers.yaml").read_text(encoding="utf-8"))


def build(langs=("en", "hi", "kn")) -> list[Scenario]:
    out, seen = [], {}
    for key, w in WORLDS.items():
        i = seen[w.issue] = seen.get(w.issue, -1) + 1
        for style in STYLES:
            style = SPECIAL[i] if style == "special" else style
            t, fault, need, facts = T[key], None, T[key].need, T[key].facts
            if style == "tool_down":
                fault, need, facts = DOWN[key]
            elif style == "tool_glitch":
                fault = GLITCH[key]
            elif style == "topic_switch":
                facts = (*facts, SIDE_FACT)
            for lang in langs:
                out.append(Scenario(f"{key}.{style}.{lang}", key, style, lang, t.goal, t.knows, facts, need, fault))
    return out
