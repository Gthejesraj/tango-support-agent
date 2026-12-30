# StreamCo support agent

**A support agent that checks the database before it says "you're all set".**

It works in English, Hindi and Kannada for a made-up streaming service, and comes with the conversation design and the evals behind it.

[Try the demo](https://gthejesraj.github.io/streamco-support-agent/demo/) | [Project page](https://gthejesraj.github.io/streamco-support-agent/) | [Conversation policy](design/02-conversation-policy.md) | [How it works](docs/HOW_IT_WORKS.md) | [Sample conversations](design/01-sample-conversations.md)

![Home screen: pick a situation the way you'd pick something to watch](docs/img/home.png)

Pick a situation, then chat as the member.

![A chat on the left, the reasons and the account on the right](docs/img/app.png)

Under every reply is what really changed on the account. The panel on the right shows why the agent answered that way.

## The problem

Ask a support bot "why was I charged twice?" and the right answer depends on the account. It could be a bank hold, a real mistake, a plan upgrade, or a mistake only a person can approve. The bot can't tell from the words alone.

The worse failure is a bot that says your refund is on its way when nothing happened. This project is built to prevent that and to measure it.

## How it works

```mermaid
flowchart LR
  M([Member]) --> U[Understand]
  U --> L[Look up account<br/>and help articles]
  L --> D[Decide the move]
  D --> G{Rules}
  G -- "needs a yes, or explain" --> R[Write reply]
  G -- "said yes, verify, hand off" --> A[Act, then look again]
  A --> R
  R --> C{Reply matches<br/>the database?}
  C -- no --> R
  C -- yes --> M
  classDef model fill:#ffc145,stroke:#26143b,color:#26143b
  classDef code fill:#dff3ea,stroke:#0b6e4f,color:#26143b
  class U,D,R model
  class L,G,A,C code
```

Yellow is the model. Green is plain code. The model handles language and judgement, and code handles permission, money and truth.

- **20 situations** across 5 issues: charged twice, cancelled but billed, plan or refund, TV errors (including a live final that won't start), stranger in the account
- **Nothing changes without a yes**, and a yes runs exactly what was offered
- **No code is sent to a hacked email**, and nothing changes until the member is verified
- **If a tool goes silent**, the agent checks what really happened before trying again
- **Handoffs carry the whole story**, so nobody has to repeat it

## The design work

| Question | Where it's answered |
|---|---|
| What should a good conversation sound like? | [15 sample conversations](design/01-sample-conversations.md) |
| When should it explain, ask, act or hand off? What does it remember? | [Conversation policy](design/02-conversation-policy.md) |
| What does "good" mean, and what blocks a release? | [Quality standard](design/05-quality-standard.md) |
| Where could it hurt someone? | [Risks](design/06-risks.md) |
| How does it grow to a new language or country? | [New market guide](design/07-new-market-guide.md) |
| Do real people understand it? | [User testing plan](design/04-user-testing.md), not run yet |
| What did the evidence change? | [Case study](design/03-case-study.md), waiting for the first real run |

## Run it

```bash
docker compose up --build
```

Open http://localhost:8000. No key needed: demo mode uses hand-written rules in place of a model.

Without Docker:

```bash
pip install -e '.[dev]'
(cd ui && npm ci && npm run build)
streamco serve
```

The browser demo in `docs/demo` needs no server. It replays the real agent's answers for a set of member replies. Rebuild it with `python scripts/build_demo.py`, then `npm run build:demo` in `ui/`.

To talk to it freely, copy `.env.example` to `.env` and add any OpenAI-compatible model (OpenAI, Ollama, vLLM and others).

## The evals

Three versions face the same 180 conversations: **A** a scripted menu, **B** a basic LLM with every tool, **C** this agent. Some members are angry or vague, some change topic, and some tools break halfway.

A simulated member plays the customer. A judge reports what the agent claimed. Then code compares each claim with what changed in the database.

```bash
streamco eval --limit 6     # small trial
streamco eval               # full run
streamco insights results/<run>  # where chats struggle, and what to read first
streamco label results/<run>     # check the judge against yourself
```

### Results

**Not run yet.** The harness works end to end offline, but the comparison needs a real model. Results will go here with the transcripts, including the ones that failed.

## Tests

```bash
pytest
```

They cover the refund and security rules, all 180 scenarios in demo mode, the scorer, MCP and the web app. One test swaps in a hostile model that tries to refund without asking and then lies about it. The rules stop both.

## Limits

- Everything is simulated: the company, the accounts and the members.
- Demo mode only understands the built-in situations.
- The check for false "done" claims relies on the model's own list plus known phrases, so unusual wording can get past it. The evals measure how often.
- The Hindi and Kannada wording still needs a full native review.
- No user tests yet. [The plan is here](design/04-user-testing.md).

## What's inside

```
design/      sample conversations, policy, quality standard, risks, new market guide, case study
knowledge/   help articles (some out of date on purpose) and wording in 3 languages
src/streamco the agent, tools, rules, MCP server, web API and evals
ui/          React app
docs/        project page and walkthrough
tests/
```

Built with LangGraph, MCP, FastAPI, PostgreSQL and React.

MIT licensed. StreamCo isn't a real company.
