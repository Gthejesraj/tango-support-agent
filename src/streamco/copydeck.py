from __future__ import annotations

import re
from functools import lru_cache

import yaml

from .languages import default_for, script_of
from .paths import ROOT

# Languages with hand-written wording. Every other language is written by the model.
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
    lang = lang if lang in LANGS else "en"
    text = deck()[key][lang].format(**values)

    def date(m: re.Match) -> str:  # nobody says 2027-01-14 out loud
        month, day = MONTHS[lang][int(m[2]) - 1], int(m[3])
        return f"{day} {month}" if lang == "hi" else f"{month} {day}"

    return re.sub(r"(\d{4})-(\d\d)-(\d\d)", date, text)


def detect_language(text: str, default: str = "en") -> str:
    """By writing system only. For the scripted bot and offline mode, which have no model to ask."""
    script = script_of(text)
    return default if script is None else default_for(script)
