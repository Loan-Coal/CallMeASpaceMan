"""Multilingual SKOS labels.

SKOS integrity rule: at most ONE skos:prefLabel per concept and language, and a pref label is never also an
alt label in the same language. We guarantee it here, so the RML mappings stay simple:
- ESCO concept: ESCO's pref/alt labels in every thesaurus language ESCO provides (en, fr, es, ar).
- Coursera skill: each spelling's language = the majority language of the courses using it; per language, the
  most frequent spelling is the pref label, the other spellings are alt labels.
Rows are flat {key, value, lang}: RML emits them with a language map (rml:languageMap) read from `lang`.
"""

from __future__ import annotations

from collections import Counter

import pandas as pd


def esco_label_rows(items: list[dict]) -> tuple[list[dict], list[dict]]:
    """(pref rows, alt rows) of {uri, value, lang} for ESCO skills, groups or occupations."""
    prefs, alts = [], []
    for item in items:
        for lang, forms in item["labels"].items():
            prefs.append({"uri": item["uri"], "value": forms["pref"], "lang": lang})
            alts += [{"uri": item["uri"], "value": a, "lang": lang} for a in forms["alt"]]
    return prefs, alts


def spelling_languages(cs: pd.DataFrame) -> pd.DataFrame:
    """One row per (skill_key, spelling): its majority course language and its frequency."""
    grouped = cs.groupby(["skill_key", "raw_skill"])["lang"]
    return grouped.agg(lambda s: Counter(s).most_common(1)[0][0]).to_frame("lang").join(
        grouped.size().rename("count")).reset_index()


def coursera_label_rows(cs: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    spellings = spelling_languages(cs).sort_values(["skill_key", "lang", "count", "raw_skill"],
                                                   ascending=[True, True, False, True])
    prefs, alts = [], []
    for (key, lang), group in spellings.groupby(["skill_key", "lang"], sort=False):
        pref = group["raw_skill"].iloc[0]
        prefs.append({"skill_key": key, "label": pref, "lang": lang})
        alts += [{"skill_key": key, "label": s, "lang": lang} for s in group["raw_skill"].iloc[1:]]
    return pd.DataFrame(prefs), pd.DataFrame(alts, columns=["skill_key", "label", "lang"]).drop_duplicates()
