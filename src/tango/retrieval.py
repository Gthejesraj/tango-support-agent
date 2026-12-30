"""Help search: plain BM25 over about 45 short articles.

No vector database on purpose. At this size keyword ranking is easy to debug, and Hindi and Kannada
are handled by having the agent search in English and reply in the member's language.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from functools import lru_cache

import yaml

from .paths import ROOT

STOP = set("a an and are be by can for from how i in is it my of on or the to was what when why with you your we".split())


def tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+(?:-[0-9]+)?", text.lower())
    return [re.sub(r"(ing|ed|es|s)$", "", w) if len(w) > 4 else w for w in words if w not in STOP]


class HelpIndex:
    def __init__(self, articles: list[dict]):
        self.articles = articles
        self.docs = [Counter(tokens(a["title"]) * 3 + tokens(a["body"])) for a in articles]
        self.avg = sum(sum(d.values()) for d in self.docs) / len(self.docs)
        df = Counter(t for d in self.docs for t in d)
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    @classmethod
    @lru_cache(maxsize=1)
    def default(cls) -> HelpIndex:
        return cls(yaml.safe_load((ROOT / "knowledge" / "articles.yaml").read_text(encoding="utf-8")))

    def search(self, query: str, k: int = 4) -> list[dict]:
        q, scored = set(tokens(query)), []
        for a, d in zip(self.articles, self.docs, strict=True):
            size = sum(d.values())
            s = sum(self.idf[t] * d[t] * 2.2 / (d[t] + 1.2 * (0.25 + 0.75 * size / self.avg)) for t in q if t in d)
            if s > 0:
                scored.append((s, a))
        scored.sort(key=lambda x: -x[0])
        return [{k_: str(a[k_]) for k_ in ("id", "title", "status", "updated", "body")} for _, a in scored[:k]]


def current_only(articles: list[dict]) -> list[dict]:
    """The designed agent never reads retired articles. The basic agent has to notice by itself."""
    return [a for a in articles if a["status"] == "current"]
