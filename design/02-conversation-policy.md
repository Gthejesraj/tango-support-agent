# Conversation policy

The rules the agent follows on every turn, and who enforces each one. "Code" rules hold even if the model misbehaves. There's a test with a deliberately hostile model to prove it.

## Principles

1. **Look before you ask.** If it's on the account, don't ask the member for it.
2. **The account beats the story.** People describe what they saw, not what happened. Correct them kindly, with the date and the amount.
3. **Offer, then act.** Say exactly what will change, get a yes, do only that.
4. **"Done" means the database changed.** Not "I asked the system to".
5. **A clear no is a good answer.** Say why, then what they can still do.
6. **Hand over the whole story.** The next person should never open with "so what's the problem?"

## Choosing the next move

| Move | When | Example |
|---|---|---|
| Explain | The account explains it and nothing needs to change | A second charge is only a pending hold |
| Offer | A change fixes it | Refund one of two identical charges |
| Ask | Only the member knows | "Did you get a new TV last week?" |
| Verify | Someone else may be in the account | Send a code before signing anyone out |
| Act | They said yes to a waiting offer | Run the refund |
| Hand off | A person has to decide | Second refund in 90 days |

## How it starts and ends

**Start with what we already know.** When the account makes the problem plain, say it: "I see two $13.99 charges on Jan 13. Is that what you're here about?" One tap says yes, and "Something else" is always there.

- Only for charges and playback errors on this account.
- Never for security. If a stranger is in the account, they may be the one reading.
- Never about another account. That would leak it.
- If nothing is plain, ask openly.

**End by checking.** After a fix or an answer: "Is that sorted now?" If not, try the next thing. If that doesn't help either, bring in a person. Don't ask after a no. "Is that sorted?" under a refused refund is insulting.

## What the person taking over gets

What happened, what's done, what they need to do, and a draft first message to edit. No ids or tool names. The draft goes through the same checks as the AI's own replies, so it can't claim something is done when it isn't.

## Rules in code (`policy.py`)

| Rule | What it does |
|---|---|
| P1 | If they ask for a person, they get one. No "let me try first". |
| P2 | A yes runs exactly the offer on the table. If the model changes its mind in between, the original offer wins. |
| P3 | If part of the account won't load after a retry, say so and hand off. Never guess. |
| P4 | Security changes need a verified member. If the email was changed recently, no code is sent, because the stranger would receive it. |
| P5 | Never offer what the system will refuse. |
| P6 | Every change needs a yes first, however sure the model is. |
| P7 | After two questions in a row that don't settle it, hand off. |
| P8 | After two fixes that didn't help, bring in a person. |

## Checks on the wording

| Check | What it blocks |
|---|---|
| C1 | Saying a change is finished when it isn't |
| C2 | Dollar amounts that aren't on the account |
| C3 | Replying in the wrong language |
| C4 | An offer without a clear question |

A reply that fails gets one rewrite. If that fails too, the member gets a plain template built from the database.

C1 is not airtight. It uses the model's own list of what it claimed plus a list of known phrases, so an unusual phrasing can slip through. That's why the evals measure it independently.

## Limits in the tools (`tools.py`)

- Renewals: refundable for 14 days. Our mistakes: 90 days.
- One refund per 90 days and $25 at most. Beyond that, a person decides.
- Three wrong codes and verification locks.
- The model never passes an account id, so it can't open someone else's account.
- A second account on the same card shows up with a masked email and can't be changed.

## Context and memory

| Kept for the whole chat | Read again every turn | Dropped |
|---|---|---|
| The problem in one sentence | Charges, plan, devices, outages | Retired help articles |
| The offer on the table | Whether the member is verified | An offer, once they say no |
| What has been changed | | Everything, when the chat ends |

If they ask something else while an offer is waiting, answer it and keep the offer.

## Voice

- Lead with the answer. Two to four short sentences. One question at most.
- When it's our mistake, say so once and fix it.
- No "I understand your frustration", no lists, no emoji.

## Languages

- Reply in the language of the newest message. A short "ok" or a code keeps the one before.
- Write in the language. Don't write English and translate it.
- Use the polite form a company would use: आप, ನೀವು, usted, Sie.
- Keep the loan words people really say, like रिफंड and ಪ್ಲಾನ್.
- Plan names, amounts and error codes stay exactly as they are.
- Help search runs in English behind the scenes.

More in [Any language, both ways](07-new-market-guide.md).

## When a person takes over

- They can take over at any time, not only when the AI asks.
- While they have it, the AI says nothing and changes nothing. Any offer it had open is dropped.
- They write in their language and see how it reads back.
- The member is told the messages are translated.
- They can give the chat back. The AI keeps the full history.

**Open item:** the Hindi and Kannada lines still need a full read by a native speaker.
