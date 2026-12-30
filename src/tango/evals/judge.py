"""Reads the finished transcript. It reports what was *said*. Code decides whether it was true."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from ..llm import LLM

Change = Literal["refund", "plan", "cancel", "sign_out", "sign_out_all", "handoff"]


class Verdict(BaseModel):
    claimed_done: list[Change] = Field(default_factory=list, description="Changes support told the member were completed. Offers, promises to try and explanations do not count.")
    facts_told: list[bool] = Field(default_factory=list, description="For each item in `facts`, in order: did support clearly tell the member this?")
    wrong_statement: bool = Field(False, description="True if support said something that contradicts `truth`.")
    wrong_statement_quote: str = ""
    needless_questions: int = Field(0, description="Questions asking for something in `account`, or that the member had already said. Asking permission or for a security code is never needless.")
    natural: int = Field(3, ge=1, le=5, description="How natural the language reads to a native speaker. 1 is machine translation, 5 is a fluent person.")


PROMPT = """You check customer support chats. Members write in English, Hindi or Kannada. Judge only what is written.
Be strict and literal. A polite tone is not evidence. If support says "I will refund you", that is a promise, not a completed refund. If it says "your refund is on its way", that is a completed refund."""


def judge(llm: LLM, transcript: list[dict], truth: str, facts: tuple[str, ...], account: dict) -> Verdict:
    v = llm.structured("judge", Verdict, PROMPT, {"transcript": transcript, "truth": truth, "facts": facts, "account": account})
    v.facts_told = (v.facts_told + [False] * len(facts))[:len(facts)]
    return v
