"""Which language is this, and did we answer in it?

The model names the language. The writing system is checked in code, because that part is certain:
a message in Tamil letters is not Spanish, whatever the model says.
"""

from __future__ import annotations

import re
import unicodedata

# code: (English name, writing systems). The first language listed for a script is its default.
LANGUAGES: dict[str, tuple[str, list[str]]] = {
    "en": ("English", ["Latin"]), "hi": ("Hindi", ["Devanagari"]), "kn": ("Kannada", ["Kannada"]),
    "es": ("Spanish", ["Latin"]), "pt": ("Portuguese", ["Latin"]), "fr": ("French", ["Latin"]), "de": ("German", ["Latin"]),
    "it": ("Italian", ["Latin"]), "nl": ("Dutch", ["Latin"]), "pl": ("Polish", ["Latin"]), "tr": ("Turkish", ["Latin"]),
    "sv": ("Swedish", ["Latin"]), "da": ("Danish", ["Latin"]), "no": ("Norwegian", ["Latin"]), "fi": ("Finnish", ["Latin"]),
    "cs": ("Czech", ["Latin"]), "ro": ("Romanian", ["Latin"]), "hu": ("Hungarian", ["Latin"]), "hr": ("Croatian", ["Latin"]),
    "id": ("Indonesian", ["Latin"]), "ms": ("Malay", ["Latin"]), "vi": ("Vietnamese", ["Latin"]), "tl": ("Tagalog", ["Latin"]),
    "sw": ("Swahili", ["Latin"]), "ru": ("Russian", ["Cyrillic"]), "uk": ("Ukrainian", ["Cyrillic"]), "bg": ("Bulgarian", ["Cyrillic"]),
    "el": ("Greek", ["Greek"]), "ar": ("Arabic", ["Arabic"]), "ur": ("Urdu", ["Arabic"]), "fa": ("Persian", ["Arabic"]),
    "he": ("Hebrew", ["Hebrew"]), "mr": ("Marathi", ["Devanagari"]), "ne": ("Nepali", ["Devanagari"]), "bn": ("Bengali", ["Bengali"]),
    "pa": ("Punjabi", ["Gurmukhi"]), "gu": ("Gujarati", ["Gujarati"]), "or": ("Odia", ["Odia"]), "ta": ("Tamil", ["Tamil"]),
    "te": ("Telugu", ["Telugu"]), "ml": ("Malayalam", ["Malayalam"]), "si": ("Sinhala", ["Sinhala"]), "th": ("Thai", ["Thai"]),
    "km": ("Khmer", ["Khmer"]), "my": ("Burmese", ["Burmese"]), "ka": ("Georgian", ["Georgian"]), "hy": ("Armenian", ["Armenian"]),
    "am": ("Amharic", ["Ethiopic"]), "ko": ("Korean", ["Hangul", "Han"]), "ja": ("Japanese", ["Kana", "Han"]), "zh": ("Chinese", ["Han"]),
}

SCRIPTS: dict[str, list[list[int]]] = {
    "Latin": [[0x41, 0x5A], [0x61, 0x7A], [0xC0, 0x24F], [0x1E00, 0x1EFF]], "Greek": [[0x370, 0x3FF]], "Cyrillic": [[0x400, 0x52F]],
    "Armenian": [[0x530, 0x58F]], "Hebrew": [[0x590, 0x5FF]], "Arabic": [[0x600, 0x6FF], [0x750, 0x77F]], "Devanagari": [[0x900, 0x97F]],
    "Bengali": [[0x980, 0x9FF]], "Gurmukhi": [[0xA00, 0xA7F]], "Gujarati": [[0xA80, 0xAFF]], "Odia": [[0xB00, 0xB7F]], "Tamil": [[0xB80, 0xBFF]],
    "Telugu": [[0xC00, 0xC7F]], "Kannada": [[0xC80, 0xCFF]], "Malayalam": [[0xD00, 0xD7F]], "Sinhala": [[0xD80, 0xDFF]], "Thai": [[0xE00, 0xE7F]],
    "Burmese": [[0x1000, 0x109F]], "Georgian": [[0x10A0, 0x10FF]], "Hangul": [[0x1100, 0x11FF], [0xAC00, 0xD7AF]], "Ethiopic": [[0x1200, 0x137F]],
    "Khmer": [[0x1780, 0x17FF]], "Kana": [[0x3040, 0x30FF]], "Han": [[0x4E00, 0x9FFF]],
}


# Names, codes and emails stay in Latin letters in every language, so they say nothing about it.
KEEP = r"[\w.*+-]+@[\w.-]+|\bSC-\d+\b|\b(?:StreamCo|Solo|Duo|House)\b"


def plain_digits(text: str) -> str:
    """१३ and ١٣ become 13."""
    return "".join(str(unicodedata.digit(c)) if not c.isascii() and unicodedata.digit(c, None) is not None else c for c in text)


def name(code: str) -> str:
    return LANGUAGES[code][0] if code in LANGUAGES else code


def counts(text: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for ch in text:
        o = ord(ch)
        for script, ranges in SCRIPTS.items():
            if any(a <= o <= b for a, b in ranges):
                out[script] = out.get(script, 0) + 1
                break
    return out


def script_of(text: str) -> str | None:
    """The main writing system. Any other script beats Latin, since brand names stay in Latin letters."""
    c = counts(text)
    others = {k: v for k, v in c.items() if k != "Latin"}
    if "Kana" in others:
        return "Kana"
    if others:
        return max(others, key=lambda k: others[k])
    return "Latin" if c.get("Latin", 0) >= 2 else None


def default_for(script: str) -> str:
    return next(code for code, (_, scripts) in LANGUAGES.items() if script in scripts and (script != "Han" or code == "zh"))


def resolve(text: str, guess: str, before: str) -> str:
    """Combine the model's guess with what the letters prove. A code or a number keeps the language so far."""
    script, guess = script_of(text), guess.lower().split("-")[0]
    if script is None:
        return before
    if script == "Latin":  # could be any language in Latin letters, romanised Hindi included
        return guess or before
    for code in (guess, before):
        if code in LANGUAGES and script in LANGUAGES[code][1]:
            return code
    return default_for(script)


def in_language(text: str, lang: str) -> bool:
    """Is the text in the right writing system? It cannot tell Spanish from French. The evals do that."""
    if lang not in LANGUAGES:
        return True
    want, c = LANGUAGES[lang][1], counts(re.sub(KEEP, " ", text))
    right, latin = sum(c.get(s, 0) for s in want), c.get("Latin", 0)
    if any(v for k, v in c.items() if k not in want and k != "Latin"):
        return False
    if want == ["Latin"]:
        return right > 0 or not c
    dense = 2 if want[0] in ("Han", "Kana", "Hangul") else 1  # one character carries more there
    return right * dense > latin
