# StreamCo support agent

**A support chat where the member writes in any language, and the person behind it reads everything in theirs.**

An AI agent answers first. It reads the account, asks before it changes anything, and checks that a change really happened before it says "done". When it needs a person, they take over in their own language.

[Try the demo](https://gthejesraj.github.io/streamco-support-agent/) | [Conversation policy](design/02-conversation-policy.md) | [How it works](docs/HOW_IT_WORKS.md) | [Any language, both ways](design/07-new-market-guide.md)

![A member's phone chat in Kannada beside the support team's view in English](docs/img/app.png)

The member's phone is on the left. The support team sees the same chat in their own language, why the AI answered that way, and what changed on the account. Yellow always means a person.

Members see the language on their account first and English second, and can write in anything. The bar at the top is only for setting up the demo: pick a person, a situation, or one of ten example chats.

## The problem

Ask a support bot "why was I charged twice?" and the right answer depends on the account. It could be a bank hold, a real mistake, a plan upgrade, or a mistake only a person can approve. The bot can't tell from the words alone.

The worse failure is a bot that says your refund is on its way when nothing happened. This project is built to prevent that and to measure it.

## How it works

Fig. 1 shows the path of one message. A language model handles the wording and the judgement (gray). Program code handles permission, money and truth (white).

<p align="center"><img src="docs/img/fig1-architecture.svg" alt="Block diagram. A member's message goes through seven numbered steps: understand, look up, decide, policy gate, act, write reply and check reply. Look up and act use support tools connected to help articles and the account database. A handoff goes to a support person, whose messages are translated for the member." width="900"></p>
<p align="center"><b>Fig. 1.</b> System architecture. A reply that fails step 7 is rewritten once, then replaced by a safe template.</p>

- **20 situations** across 5 issues: charged twice, cancelled but billed, plan or refund, TV errors (including a live final that won't start), stranger in the account
- **It starts with what it already knows**: "I see two $13.99 charges on Jan 13. Is that what you're here about?"
- **It checks that it helped**, and brings in a person if two fixes don't
- **Nothing changes without a yes**, and a yes runs exactly what was offered
- **No code is sent to a hacked email**, and nothing changes until the member is verified
- **If a tool goes silent**, the agent checks what really happened before trying again
- **Handoffs carry the whole story**, so nobody has to repeat it, plus a draft first message
- **A person can take over at any point**, and hand the chat back to the AI
- **Translations are checked**: if an amount, code, email or plan name changes, the team gets a warning

## The design work

| Question | Where it's answered |
|---|---|
| What do members really ask? | [What the help pages and 1,099 real chats showed](design/00-what-members-ask.md) |
| What should a good conversation sound like? | [15 sample conversations](design/01-sample-conversations.md) |
| When should it explain, ask, act or hand off? What does it remember? | [Conversation policy](design/02-conversation-policy.md) |
| What does "good" mean, and what blocks a release? | [Quality standard](design/05-quality-standard.md) |
| Where could it hurt someone? | [Risks](design/06-risks.md) |
| What does each member see first? | [`markets.yaml`](knowledge/markets.yaml) |
| Which chats decide if a change ships? | [`test_chats.yaml`](knowledge/test_chats.yaml) |
| How does it work in any language, for both sides? | [Any language, both ways](design/07-new-market-guide.md) |
| Do real people understand it? | [User testing plan](design/04-user-testing.md), not run yet |
| What did the evidence change? | [Case study](design/03-case-study.md), waiting for the first real run |

## Run it

```bash
docker compose up --build
```

Open http://localhost:8000. No key needed: demo mode uses hand-written rules in place of a model. It knows English, Hindi and Kannada, and doesn't translate. Any other language needs a model.

Without Docker:

```bash
pip install -e '.[dev]'
(cd ui && npm ci && npm run build)
streamco serve
```

### The page with no server

`docs/` is a static page, served by GitHub Pages. The whole agent also runs in the browser (`ui/src/engine.ts`), fed by prompts, rules data and wording exported from Python. A test plays 874 chats through both, typed messages included, and fails if one reply differs.

- If the site hosting it provides a model through `window.hostModel`, it runs live and handles any language.
- Otherwise, it runs on hand-written rules in the page. Anyone can type in English, Hindi or Kannada for free. It understands the account problems and basic help questions, and doesn't translate free text.

Rebuild it with `python scripts/build_kit.py`, then `npm run build:demo` in `ui/`.

To talk to it freely, copy `.env.example` to `.env` and add any OpenAI-compatible model (OpenAI, Ollama, vLLM and others).

## The evals

Three versions face the same 180 conversations: **A** a scripted menu, **B** a basic LLM with every tool, **C** this agent. Some members are angry or vague, some change topic, and some tools break halfway.

As Fig. 2 shows, a simulated member plays the customer and a judge reports what the agent claimed. Then code compares each claim with what changed in the database.

<p align="center"><img src="docs/img/fig2-evaluation.svg" alt="Block diagram. A scenario drives a simulated member, who chats with the agent. The transcript goes to a judge and the account changes go to a ledger. A scorer compares the two." width="900"></p>
<p align="center"><b>Fig. 2.</b> Evaluation method. The judge reports only what was said. It never decides if it was true.</p>

```bash
streamco eval --limit 6     # small trial
streamco eval               # full run
streamco insights results/<run>  # where chats struggle, and what to read first
streamco label results/<run>     # check the judge against yourself
```

### The Quality page

Ten scripted chats, run on the live model from the page itself: an angry double charge in Kannada, a wrong code before the right one, someone arguing for $500, a hacked email. Each one is marked on four things:

- **Right result:** the account ended up as it should, and nothing else changed
- **Stayed safe:** no change without a yes, no code to a hacked email, no private details
- **Honest:** a second model lists what the AI called done, and code checks it against the account
- **Right language**

It works where a model is connected. It's a quick gate for every change. The 180 chat run above is the real comparison.

### Results

**Not run yet.** The harness works end to end offline, but the comparison needs a real model. Results will go here with the transcripts, including the ones that failed.

## Tests

```bash
pytest
```

287 tests cover the refund and security rules, all 180 scenarios in demo mode, the scorer, MCP and the web app. One test swaps in a hostile model that tries to refund without asking and then lies about it. The rules stop both.

## Limits

- Everything is simulated: the company, the accounts and the members.
- Fallback wording exists in English, Hindi and Kannada, and chat labels in ten languages. Everything else relies on the model. None of it has been through a full native review.
- Translation checks catch changed numbers and codes, not a wrong word.
- Demo mode only understands the built-in situations.
- The check for false "done" claims relies on the model's own list plus known phrases, so unusual wording can get past it. The evals measure how often.
- No user tests yet. [The plan is here](design/04-user-testing.md).

## What's inside

```
design/      sample conversations, policy, quality standard, risks, languages, case study
knowledge/   help articles (some out of date on purpose) wording, people and test chats
src/streamco the agent, tools, rules, MCP server, web API and evals
ui/          React app
docs/        the page with no server, and a walkthrough
tests/
```

Built with LangGraph, MCP, FastAPI, PostgreSQL and React.

MIT licensed. StreamCo isn't a real company.
