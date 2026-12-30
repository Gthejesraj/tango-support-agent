# Taking it to a new market

What stays the same everywhere, what changes, and the order to do it in.

## Stays the same

The moves, rules P1 to P7, the tools, the scenarios and the quality bar. A member in any market gets the same outcome for the same situation.

## Changes

| | Example |
|---|---|
| **Politeness** | Hindi आप, Kannada ನೀವು. Some languages need more than two levels. |
| **Loan words** | रिफंड beats धनवापसी. Ask what people type, not what a dictionary says. |
| **Mixed writing** | "refund kab milega" is Hindi in English letters. Reply in the language, and check which script people expect. |
| **Yes and no** | A polite "let me see" can be a no. It must never count as a yes. |
| **Dates and money** | "14 जनवरी", local currency, local decimal marks |
| **Rules** | Refund windows and cancellation rights differ by law. They belong in the tools, not in the wording. |

## Steps

1. Ask 3 native speakers how they'd complain about each of the 5 issues. Those become the openers.
2. Write `copy.yaml` from the situation, without looking at the English.
3. Have a different native speaker read every line aloud.
4. Add the language to `LANGS`, the month names and the script check. Tests fail if any line or placeholder is missing.
5. Run the 60 scenarios in that language. Compare with English on the same situations.
6. Watch 3 real people use it.
7. Release when the gap is inside the bar in [the quality standard](05-quality-standard.md).

## Known gap

Replies to romanised Hindi and Kannada come back in native script today. Whether people prefer that is a question for the user tests.
