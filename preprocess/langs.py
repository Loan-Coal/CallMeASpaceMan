"""Languages of the thesaurus, and course-language detection.

Decision 23/11: a multilingual thesaurus in the 5 languages below (one skos:prefLabel per language).
Measured on the 6,093 courses (detection below): en 5,219 · es 397 · zh 133 · fr 98 · ar 83 · pt 59 · ja 20 · ru 19
-> 5,930 kept. Chinese courses mostly have no skills listed.
ESCO provides en/es/fr/ar labels (not zh), so Spanish, French and Arabic Coursera skills can merge with ESCO too.
"""

from __future__ import annotations

import re

from langdetect import DetectorFactory, LangDetectException, detect_langs

LANGS = ("en", "fr", "es", "zh", "ar")
_ALIASES = {"zh-cn": "zh", "zh-tw": "zh"}
_MAX_CHARS = 1000
_SCRIPTS = (  # non-Latin scripts identify the language deterministically (kana/hangul before CJK ideographs)
    (re.compile(r"[぀-ヿ]"), "ja"), (re.compile(r"[가-힯]"), "ko"),
    (re.compile(r"[一-鿿]"), "zh"), (re.compile(r"[؀-ۿ]"), "ar"),
    (re.compile(r"[Ѐ-ӿ]"), "ru"),
)
# Half the courses have no description: a short English title ("Pixel Art for Video Games") is easily
# misread as Catalan. So a NON-English verdict needs strong evidence; otherwise the course counts as English.
_MIN_PROB = 0.95
_MIN_CHARS = 40

DetectorFactory.seed = 0  # langdetect is random by default: fix it so runs are reproducible


def detect_lang(*texts: str) -> str:
    """Detect on title + description + skills; empty parts (missing values) are skipped."""
    text = ". ".join(t for t in texts if t)[:_MAX_CHARS]
    for pattern, code in _SCRIPTS:
        if pattern.search(text):
            return code
    if not text.strip():
        return "en"
    try:
        best = detect_langs(text)[0]
    except LangDetectException:
        return "en"
    code = _ALIASES.get(best.lang, best.lang)
    strong = best.prob >= _MIN_PROB and len(text) >= _MIN_CHARS
    return code if code == "en" or strong else "en"
