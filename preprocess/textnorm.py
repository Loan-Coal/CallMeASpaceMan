"""Skill-name normalization shared by BOTH sources, and IRI slugs.

normalize() is the MATCHING key: Coursera and ESCO labels are equal iff their normalize() are equal.
Rules (each one is a report line; gate 23/11: exact coverage of mentions 18.6% -> 21.4% with rules 4-5):
1. lowercase; "&" -> "and"
2. symbols that ARE the name become words: "C++" -> "c plus plus", "C#" -> "c sharp", ".NET" -> "dot net"
3. any other punctuation (hyphens, dots, slashes...) -> space: "decision-making" == "decision making"
4. drop parenthesised qualifiers: "Python (computer programming)" == "python", "Database (DBMS)" == "database"
5. drop a trailing " programming": "Python Programming" == "python", "R Programming" == "r"
6. collapse whitespace
No singularization: naive suffix stripping breaks words ("analysis" -> "analysi").

slugify() builds IRI local names from the LABEL (rules 1-3 + 6 only, so keys stay readable:
'Python (computer programming)' -> 'python-computer-programming'), transliterated to ASCII.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata

_SYMBOLS = (("c++", " c plus plus "), ("c#", " c sharp "), ("f#", " f sharp "), (".net", " dot net "),
            ("+", " plus "), ("#", " sharp "))
_PARENTHESES = re.compile(r"\([^)]*\)")
_NON_WORD = re.compile(r"[\W_]+")
_TRAILING_PROGRAMMING = re.compile(r"(?<=\S) programming$")


def _base(label: str) -> str:
    """Rules 1, 2, 3, 6."""
    text = label.lower().replace("&", " and ")
    for symbol, word in _SYMBOLS:
        text = text.replace(symbol, word)
    return " ".join(_NON_WORD.sub(" ", text).split())


def normalize(label: str) -> str:
    return _TRAILING_PROGRAMMING.sub("", _base(_PARENTHESES.sub(" ", label)))


def slugify(label: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", _base(label)).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")
    if slug:
        return slug
    # non-Latin script (e.g. a skill written in Chinese): stable opaque key instead of an empty one
    return "s-" + hashlib.sha1(label.encode("utf-8")).hexdigest()[:10]
