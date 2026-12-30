from __future__ import annotations

import re
from functools import lru_cache

import yaml

from .paths import ROOT

LANGS = {"en": "English", "hi": "Hindi", "kn": "Kannada"}


@lru_cache(maxsize=1)
def deck() -> dict:
    return yaml.safe_load((ROOT / "knowledge" / "copy.yaml").read_text(encoding="utf-8"))


MONTHS = {
    "en": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(),
    "hi": "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split(),
    "kn": "ಜನವರಿ ಫೆಬ್ರವರಿ ಮಾರ್ಚ್ ಏಪ್ರಿಲ್ ಮೇ ಜೂನ್ ಜುಲೈ ಆಗಸ್ಟ್ ಸೆಪ್ಟೆಂಬರ್ ಅಕ್ಟೋಬರ್ ನವೆಂಬರ್ ಡಿಸೆಂಬರ್".split(),
}


def say(key: str, lang: str, **values) -> str:
    text = deck()[key][lang].format(**values)

    def date(m: re.Match) -> str:  # nobody says 2027-01-14 out loud
        month, day = MONTHS[lang][int(m[2]) - 1], int(m[3])
        return f"{day} {month}" if lang == "hi" else f"{month} {day}"

    return re.sub(r"(\d{4})-(\d\d)-(\d\d)", date, text)


def detect_language(text: str, default: str = "en") -> str:
    """By script. Romanised Hindi or Kannada looks like English here, so the model gets a say too."""
    if re.search(r"[\u0C80-\u0CFF]", text):
        return "kn"
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    return "en" if re.search(r"[A-Za-z]{2}", text) else default


def in_language(text: str, lang: str) -> bool:
    """Is the reply mostly in the right script? Plan names and amounts stay in Latin letters."""
    indic = len(re.findall(r"[\u0C80-\u0CFF]" if lang == "kn" else r"[\u0900-\u097F]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    other = len(re.findall(r"[\u0900-\u097F\u0C80-\u0CFF]", text)) - (indic if lang != "en" else 0)
    return latin > 0 and other == 0 if lang == "en" else indic > latin and other == 0
