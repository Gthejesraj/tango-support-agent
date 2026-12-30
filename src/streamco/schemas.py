from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Issue = Literal["double_charge", "cancelled_but_billed", "plan_change", "playback", "account_security", "other"]
Move = Literal["answer", "clarify", "confirm", "act", "verify", "escalate"]
Why = Literal["asked", "refund_review", "failed", "cannot_verify", "email_changed", "takeover", "stuck", "not_fixed"]


class Understanding(BaseModel):
    """What the member just said."""

    language: str = Field("en", description="ISO 639-1 code of the newest message, any language. Romanised Hindi is hi. If the message is too short to tell, repeat language_so_far.")
    english: str = Field("", description="The newest message translated to English, word for word in meaning. Empty if it is English.")
    issue: Issue = Field("other", description="The main problem of the conversation. Keep the earlier one unless they clearly moved on.")
    summary: str = Field("", description="One English sentence: what they want and any facts they gave.")
    help_query: str = Field("", description="English keywords for the help center.")
    reply_to_offer: Literal["yes", "no", "unclear", "none"] = Field("none", description="Their answer to `offer_waiting`. 'yes' only for a clear yes. 'none' if nothing is waiting.")
    wants: list[Literal["refund", "cancel", "change_plan"]] = Field(default_factory=list)
    new_plan: Literal["Solo", "Duo", "House"] | None = Field(None, description="Only a plan they named themselves or clearly described.")
    code: str | None = Field(None, description="A 6 digit code, if they typed one.")
    cannot_get_code: bool = Field(False, description="True if they say they cannot open the email on file.")
    knows_device: Literal["yes", "no", "unknown"] = Field("unknown", description="Did they say the new device is theirs?")
    wants_person: bool = Field(False, description="True only if they ask for a human.")
    side_question: str = Field("", description="A second, unrelated question, in English. Empty if none.")
    still_stuck: bool = Field(False, description="True if they say the last fix or answer did not help.")
    finished: bool = Field(False, description="True if they only say thanks or goodbye.")
    upset: bool = False


class Action(BaseModel):
    name: Literal["refund_charge", "change_plan", "cancel_membership", "sign_out_device", "sign_out_all_devices"]
    charge_id: str | None = None
    plan: Literal["Solo", "Duo", "House"] | None = None
    device_id: str | None = None

    def args(self) -> dict:
        return self.model_dump(exclude={"name"}, exclude_none=True)


class Handoff(BaseModel):
    queue: Literal["billing", "technical", "security"] = "billing"
    priority: Literal["normal", "urgent"] = "normal"
    why: Why = "stuck"
    open_question: str = Field("", description="The one thing the person taking over has to decide or find out.")


class Decision(BaseModel):
    """The next move. Code checks it before anything happens."""

    move: Move
    actions: list[Action] = Field(default_factory=list, description="For confirm: every change to offer, together.")
    handoff: Handoff | None = None
    draft: str = Field("", description="The point to get across, with the exact facts from the evidence.")
    check_in: bool = Field(True, description="For answer: False after a refusal or when they are only saying goodbye. Otherwise True, and the chat asks whether it is sorted.")
    reason: str = Field("", description="One sentence on why this move, naming the evidence.")


class Reply(BaseModel):
    text: str
    english: str = Field("", description="An exact English translation of text, so the team can check it. Empty if text is English.")
    says_done: list[str] = Field(default_factory=list, description="Tool names of every change the text says is finished.")


class Turn(BaseModel):
    """What every agent version returns."""

    text: str
    language: str = "en"
    trace: dict = Field(default_factory=dict)
    ended: bool = False
