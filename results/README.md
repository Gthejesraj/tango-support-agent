# Results

Nothing here yet. The comparison needs a run with a real model:

```bash
cp .env.example .env     # add a model
streamco eval --limit 6  # a small trial first, to check cost and setup
streamco eval            # the full run: 3 versions x 180 chats
```

Each run gets its own folder with `config.json`, every transcript in `runs.jsonl`, and `report.md`. Offline smoke tests go to `results/smoke`, which is ignored by git because they prove the plumbing and nothing else.

Before trusting the numbers, label a blind sample by hand:

```bash
streamco label results/<run>   # makes labels.csv, 40 chats, no version names
streamco agree results/<run>   # after filling it in: how often the judge agrees with you
```
