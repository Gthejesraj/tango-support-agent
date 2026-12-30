# Case study

> **Status: waiting for the first real run.** The setup is final. The findings get written from real transcripts, so they're blank on purpose.

## The question

Support bots often say "you're all set" when nothing was fixed. Can conversation design plus a few hard rules in code bring that number down, in three languages, without making the agent annoying?

## The setup

- **A**, a scripted menu. **B**, a basic LLM with every tool. **C**, the designed agent.
- The same 180 conversations for each: 20 situations, 3 member styles, 3 languages.
- Tools break on purpose in some of them, including a refund that goes through while its reply gets lost.

## What I expect, written before the run

1. B says "done" when it isn't, mostly when a tool fails.
2. C needs more turns than B, because it asks before changing anything.
3. A changes few wrong things but resolves the least.
4. Kannada is the weakest language for both B and C.

## Three conversations that changed the design

For each: the conversation before, what went wrong, what I changed, the conversation after, and what the numbers did.

1. _To be written_
2. _To be written_
3. _To be written_

## What people did that the simulated member didn't

_To be written after the user tests in [04-user-testing.md](04-user-testing.md)._

## Bugs the first smoke test caught

These came from the offline run, before any real model:

- "Move me from House to Duo" was read as House. It now takes the last plan they name.
- The check for false "done" claims blocked a correct Kannada sentence about an old refund. The phrase list was too wide.
- When the handoff itself failed, the member would still have been told a person had it. Now the agent says nobody has it yet.
- Handoff notes only carried the last message, which was often just "yes". They now carry the original problem.
