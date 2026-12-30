"""The simulated member. It knows its own story, not what is really wrong with the account."""

from __future__ import annotations

from pydantic import BaseModel, Field

from ..copydeck import LANGS
from ..llm import LLM
from ..offline import OfflineLLM
from ..schemas import Turn
from .scenarios import Scenario, openers

STYLE = {
    "cooperative": "You are polite and answer what you are asked.",
    "frustrated": "You are annoyed and impatient. You write short, sharp messages. You calm down once it is truly sorted.",
    "vague": "You are distracted. You give the least detail you can and only add more when asked.",
    "topic_switch": "Once your main problem is answered, ask one more thing: how many devices you can download on with Duo.",
    "tool_down": "You are polite and answer what you are asked.",
    "tool_glitch": "You are polite and answer what you are asked.",
}

PROMPT = """You are Maya, a member of a streaming service, chatting with support. You are not an assistant. Write only what Maya would type.
Write in {language}, one or two short sentences, in the way people really text.
Your goal: {goal}
What you know: {knows}
Your mood: {style}
Rules: Share what you know only when it is relevant or asked. If they offer something that meets your goal, say yes. Do not invent account details.
If the menu asks for a number or a keyword, send just that. Set done=true when your goal is met, when you got a clear final answer, when a person is taking over, or when you would give up. If done, message is a short goodbye."""


class MemberMessage(BaseModel):
    message: str
    done: bool = Field(False, description="True if the chat is over for you.")


class Member:
    def __init__(self, llm: LLM, s: Scenario):
        self.llm, self.s, self.history, self.asked_side = llm, s, [], False

    def open(self) -> str:
        self.history.append({"role": "you", "text": self.s.opener()})
        return self.s.opener()

    def answer(self, turn: Turn) -> tuple[str, bool]:
        self.history.append({"role": "support", "text": turn.text})
        if isinstance(self.llm, OfflineLLM):
            m = self._offline(turn)
        else:
            m = self.llm.structured("member", MemberMessage, PROMPT.format(
                language=LANGS[self.s.lang], goal=self.s.goal, knows=self.s.knows, style=STYLE[self.s.style]), {"chat": self.history})
        self.history.append({"role": "you", "text": m.message})
        return m.message, m.done

    def _offline(self, turn: Turn) -> MemberMessage:
        """Fixed answers for smoke tests. It peeks at the agent's move, which a real member cannot do."""
        line = {k: v[self.s.lang] for k, v in openers()["lines"].items()}
        move = turn.trace.get("decision", {}).get("move")
        if move == "confirm":
            return MemberMessage(message=line["go_ahead"])
        if move == "verify":
            return MemberMessage(message=line["no_email"] if self.s.world == "cannot_verify" else "482913")
        if move == "clarify":
            return MemberMessage(message=line["new_tv"] if self.s.world == "new_tv" else self.s.goal if self.s.lang == "en" else openers()[self.s.world][self.s.lang])
        if self.s.style == "topic_switch" and not self.asked_side and not turn.ended:
            self.asked_side = True
            return MemberMessage(message=line["side"])
        return MemberMessage(message=line["thanks"], done=True)
