# What members really ask

What I looked at before changing the design, what it said, and what changed. December 2026.

## Sources

1. **A streaming service's public help pages:** [charged twice](https://help.netflix.com/en/node/124410), [charged after cancelling](https://help.netflix.com/en/node/124418) and the [help home](https://help.netflix.com/en).
2. **1,099 real support chats** from [TweetSumm](https://github.com/guyfe/Tweetsumm), an open dataset of public Twitter support conversations with summaries written by people. 73 of them are about music or video streaming.

No chat text is copied into this repo.

## What it said

| Finding | Where from |
|---|---|
| Someone restarting the account by accident is the reason given for being billed after cancelling | Help page |
| Two charges in a month are usually a plan upgrade or an extra member | Help page |
| The help home leads with password, email, sign in, payment card and title requests | Help home |
| Support asked for account, device or version details in 36 of 73 streaming chats (49%) | Summaries |
| Support moved the person to a private message or another channel in 29 of 73 (40%) | Summaries |
| Advice was restart, log out or reinstall in 23 of 73 (32%) | Summaries |
| The summary says the problem got fixed in 5 of 73 (7%) | Summaries |

**How far to trust this.** I counted words in short summaries, not full chats, so treat the percentages as rough. The chats are from around 2017 and public, so they lean towards complaints. None are from the service whose help pages I read. "Not marked fixed" doesn't mean it wasn't fixed. It means nobody could tell.

## What changed

| Before | Now | Why |
|---|---|---|
| "How can we help?" | "I see two $13.99 charges on Jan 13. Is that what you're here about?" | Half the streaming chats started with support asking for details |
| The chat stopped after an answer | "Is that sorted now?" and a next step if not | In most chats nobody could tell if it got fixed |
| A cancellation that was never finished | An account restarted from the living room TV | It's the reason real members get |
| No help on basics | Articles for sign in, email, card, extra member and title requests | They lead the help home |

## Still missing

- A failed payment has a help article but no scenario yet.
- Extra member charges look like duplicates and aren't tested.
- I haven't seen a single real chat from a streaming service's own support channel. That's what I'd ask for on day one.
