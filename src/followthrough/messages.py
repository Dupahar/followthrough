"""Messages to patients.

Stigma is a documented reason people drop out of TB follow-up (Samastipur,
BMJ Open 2020), and anyone can read a phone's screen. So patient-facing text
must never name the disease, the test, the body part or a result. Every
rendered message, including the values filled into it, is checked against a
list of forbidden terms before it is stored or sent.
"""

from __future__ import annotations

import re
import string
from types import MappingProxyType

TEMPLATES = MappingProxyType(
    {
        "reminder_en": (
            "Namaste {name}. This is {clinic}. Please visit {place} on {date} "
            "for your follow-up appointment. To change the time, call {phone}."
        ),
        "reminder_hi": (
            "नमस्ते {name}। यह {clinic} से संदेश है। कृपया अपनी फॉलो-अप मुलाकात के लिए "
            "{date} को {place} आएँ। समय बदलने के लिए {phone} पर कॉल करें।"
        ),
        "missed_en": (
            "Namaste {name}. This is {clinic}. We missed you at your follow-up "
            "appointment. Please call {phone} to choose a new time."
        ),
        "missed_hi": (
            "नमस्ते {name}। यह {clinic} से संदेश है। आप अपनी फॉलो-अप मुलाकात पर नहीं आ पाए। "
            "नया समय चुनने के लिए कृपया {phone} पर कॉल करें।"
        ),
    }
)

# Latin-script terms are matched as whole words, case-insensitively.
_FORBIDDEN_WORDS = (
    "tb",
    "tuberculosis",
    "koch",
    "kochs",
    "dots",
    "x-ray",
    "xray",
    "x ray",
    "radiograph",
    "scan",
    "chest",
    "lung",
    "lungs",
    "sputum",
    "cough",
    "infection",
    "disease",
    "positive",
    "negative",
    "result",
    "results",
    "diagnosis",
    "nikshay",
    "ni-kshay",
)
_FORBIDDEN_RE = re.compile(
    r"(?<![a-z0-9])(" + "|".join(re.escape(w) for w in _FORBIDDEN_WORDS) + r")(?![a-z0-9])", re.I
)

# Devanagari terms are matched as substrings (word boundaries are unreliable there).
_FORBIDDEN_DEVANAGARI = (
    "टीबी",
    "टी.बी",
    "क्षय",
    "तपेदिक",
    "एक्स-रे",
    "एक्सरे",
    "बलगम",
    "फेफड़",
    "छाती",
    "संक्रमण",
    "बीमारी",
    "रिपोर्ट",
    "पॉजिटिव",
    "नेगेटिव",
    "निक्षय",
)


class UnsafeMessage(ValueError):
    """The message would reveal health information."""


def forbidden_terms_in(text: str) -> list[str]:
    found = [m.group(1).lower() for m in _FORBIDDEN_RE.finditer(text)]
    found += [term for term in _FORBIDDEN_DEVANAGARI if term in text]
    return found


def template_fields(template_id: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(TEMPLATES[template_id]) if name}


def render(template_id: str, **fields: str) -> str:
    if template_id not in TEMPLATES:
        raise KeyError(f"unknown template {template_id!r}")
    missing = template_fields(template_id) - fields.keys()
    if missing:
        raise ValueError(f"missing fields for {template_id}: {sorted(missing)}")
    text = TEMPLATES[template_id].format(**fields)
    found = forbidden_terms_in(text)
    if found:
        raise UnsafeMessage(f"message would reveal health information: {sorted(set(found))}")
    return text
