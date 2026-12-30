# Any language, both ways

A member can write in any language. The person behind the chat reads everything in theirs. This is how it works, where it can go wrong, and how to take a language from "it works" to "it's good".

## What the member sees first

One message in English and one in the local language, based on the country. Not a list of languages.

- **Two is enough.** A long list makes people hunt for theirs, and it says "demo", not "for you".
- **It's a starting point, not a limit.** A Hindi speaker in Germany can just write in Hindi.
- **The window follows the member.** The greeting, buttons and quick replies switch to the language they write in. Languages without written labels fall back to English for the buttons only.
- **It always says who is answering:** the AI, or Sam from the support team.
- **A country isn't a language.** India has two entries here and needs many more. In a real product the account's language setting should win over the country.

Adding a country is one line in `markets.yaml`, plus labels and first messages if the language is new. A test checks that nothing is missing.

## What happens to one message

1. The model names the language. Code checks the letters: a message in Tamil script isn't Spanish, whatever the model says.
2. The agent works on the account and the facts, which are the same in every language.
3. It writes the reply **in** the member's language instead of writing English and translating it.
4. The support person sees the same message in their own language, with the original underneath.
5. If the person takes over, they write in their language. It goes out in the member's, and they see it read back so they can catch a wrong meaning.

## What the checks catch

| Check | Catches |
|---|---|
| T1 | An amount, date number, email, error code or plan name that got lost |
| T2 | One that appeared from nowhere |
| T3 | Text in the wrong writing system |

`13,99 $`, `$13.99` and `१३.९९ $` count as the same amount. A failed check gets one retry. After that the message still shows, with a warning next to it.

**What they don't catch:** a wrong word. "Refund" turning into "discount" passes every check. That's what the read-back, native review and user tests are for.

## Three levels of support

| Level | Means | Today |
|---|---|---|
| **Works** | The model handles it, and the checks run | Any language the model knows |
| **Written** | A person wrote the fallback wording | English, Hindi, Kannada |
| **Proven** | Passed the evals and a native review | None yet |

Don't promise "we support 50 languages" when it means level one.

## Moving a language up

1. Ask 3 native speakers how they'd complain about each of the 5 issues. Those become the first messages in `openers.yaml`.
2. Write its lines in `copy.yaml` from the situation, without looking at the English.
3. Have a different native speaker read every line aloud.
4. Run the 60 scenarios in it. Compare with English on the same situations.
5. Watch 3 real people use it.
6. It's proven when the gap is inside the bar in [the quality standard](05-quality-standard.md).

## Things that differ by market

- **Politeness.** आप, ನೀವು, usted, Sie. Some languages need more than two levels.
- **Loan words.** रिफंड beats धनवापसी. Ask what people type, not what a dictionary says.
- **Yes and no.** A polite "let me see" can be a no. It must never count as a yes.
- **Short replies.** "ok" says nothing about language, so the chat keeps the one it had.
- **Rules.** Refund windows and cancellation rights differ by law. They belong in the tools, not in the wording.

## Open questions

- Romanised Hindi and Kannada get answers in native script. Is that what people want?
- The local labels and first messages in `markets.yaml` and `openers.yaml` are drafts and need a native speaker.
- Should the member be told a person's messages are translated? I think yes. It isn't built.
