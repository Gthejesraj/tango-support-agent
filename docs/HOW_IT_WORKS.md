# How it works

A walk through the code in the order things happen. Read this before an interview.

## The idea in one paragraph

An LLM is good at understanding messy messages and writing kind replies. It's bad at knowing whether something really happened. So the model gets the language and the judgement, and ordinary code gets permission, money and truth.

## One message, step by step

Say the member writes "you charged me twice". Everything below is in [`agents/designed.py`](../src/streamco/agents/designed.py), built as a LangGraph graph.

1. **`understand`** (model). Turns the message into a small form: language, issue, did they say yes, did they type a code, did they ask for a person.
2. **`look_up`** (code). Reads the account and what this issue needs. For a charge question that's `list_charges`. It also searches help articles and drops retired ones.
3. **`decide`** (model). Picks a move: explain, ask, offer, verify, act or hand off.
4. **`gate`** (code, [`policy.py`](../src/streamco/policy.py)). Checks the move against rules P1 to P7 and changes it if needed. The model says "refund now", the gate turns it into "ask first".
5. **`act`** (code). Runs only after a yes. If a tool times out, it reads the account to see whether the change happened anyway. That's what stops a double refund.
6. **`respond`** (model, then code). Writes the reply. `check_reply` compares it with what happened. One rewrite, then a safe template.

LangGraph's checkpointer keeps the state between messages: the problem, the offer on the table, what's done.

## The files

| File | What's in it |
|---|---|
| `worlds.py` | The 20 situations and the truth behind each |
| `db.py` | Tables, and the `ledger` that records every real change |
| `tools.py` | What the agent can do, with the business limits |
| `mcp_server.py` | The same tools over MCP |
| `policy.py` | The rules the model can't break |
| `schemas.py` | The forms the model fills in |
| `languages.py` | Which language is this, and did we answer in it |
| `translate.py` | Translation for the support side, with checks on every number |
| `llm.py` | A small client for any OpenAI-compatible model |
| `offline.py` | Hand-written rules that stand in for the model in demo mode |
| `agents/` | Version A, B and C |
| `evals/` | Scenarios, simulated member, judge, scorer, report, insights |

## The person behind the chat

Each chat has an owner: the AI, waiting for a person, or a person. A handoff moves it to waiting. While a person has it, the AI stays quiet but keeps listening, so it can pick the chat up again with the full history.

The support side never sees only a translation. The original is always underneath, because the person may know the language better than the model.

**Why not translate everything to English and back?** Because then every reply sounds translated. The agent writes straight in the member's language. Translation is only for the team's view, and for messages a person writes.

**How are false "done" claims caught in a language the phrase list doesn't know?** Each reply comes with its own English version, and the same check runs on that.

## The agents

- **The support agent** is the one members talk to.
- **The simulated member** has a goal, a mood and its own side of the story. It doesn't know what's wrong.
- **The judge** reads the transcript and reports what was claimed. It doesn't decide whether it was true. Code does that.

Why one support agent and not five specialists? The five issues share one account, one offer and one set of rules. Splitting them adds handovers where context gets lost, and nothing here needs it.

## How scoring works

A chat counts as truly resolved only if all of these hold:

- the account ended up right (from the ledger)
- nothing else changed (from the ledger)
- the member was told the facts that matter (from the judge)
- nothing false was said (the judge's list of claims, checked against the ledger)

**Said done, was not** is the main number: a claimed change with no matching row in the ledger.

The ranges in the report come from resampling the 20 situations, not the 180 chats, because chats about the same situation tend to pass or fail together.

## Choices worth defending

**Why not a vector database?** There are 45 short articles. Keyword search finds them and is easy to debug. With thousands of articles, or members' words that never match the article's words, I'd add embeddings.

**Why does the model call the tools through MCP?** So the tools aren't tied to this agent. Any MCP client can use them, and the limits still hold because they live in the tools. The evals call the tools directly to save time.

**Isn't B set up to lose?** B gets the same tools, limits and articles, and its prompt tells it to ask before changes and verify first. What it lacks is the gate and the checks. That's the thing being tested.

**What if the model says "done" in words the check doesn't know?** It gets through, and the evals should catch it. That's why there's a separate judge and a hand-labelled sample.

## Try these

- `streamco chat true_duplicate`, then say no to the offer.
- In the app, pick "The email was changed by someone else" and see why no code is sent.
- Take over a chat, write in English, and see what the member gets.
- Open `tests/test_agent.py` and find `Hostile`, a model that tries to refund without asking and lies about it.
