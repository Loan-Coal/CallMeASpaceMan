"""Multilingual SKOS labels for the thesaurus (and for jobs).

SKOS integrity rule: at most ONE skos:prefLabel per concept and language, and a pref label is never also an
alt label in the same language. We guarantee it here, so the RML mappings stay simple:
- ESCO-known concept: ESCO's pref label is the pref in each language ESCO provides.
- Coursera spelling: its language = the majority language of the courses using that spelling.
  It becomes the pref in that language only if ESCO gave none (always true for Coursera-only skills,
  and for Chinese, which ESCO lacks); otherwise it is an alt label.
Rows are flat {key, value, lang}: RML emits them with a language map (rml:languageMap) read from `lang`.
"""

from __future__ import annotations

from collections import Counter

import pandas as pd


def esco_label_rows(items: list[dict], key_of: dict[str, str]) -> tuple[list[dict], list[dict]]:
    prefs, alts = [], []
    for item in items:
        key = key_of[item["uri"]]
        for lang, forms in item["labels"].items():
            prefs.append({"key": key, "value": forms["pref"], "lang": lang})
            alts += [{"key": key, "value": a, "lang": lang} for a in forms["alt"]]
    return prefs, alts


def spelling_languages(cs: pd.DataFrame) -> pd.DataFrame:
    """One row per (skill_key, spelling): its majority course language and its frequency."""
    grouped = cs.groupby(["skill_key", "raw_skill"])["lang"]
    return grouped.agg(lambda s: Counter(s).most_common(1)[0][0]).to_frame("lang").join(
        grouped.size().rename("count")).reset_index()


def coursera_label_rows(cs: pd.DataFrame, esco_prefs: dict[tuple[str, str], str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    spellings = spelling_languages(cs).sort_values(["skill_key", "lang", "count", "raw_skill"],
                                                   ascending=[True, True, False, True])
    prefs, alts = [], []
    for (key, lang), group in spellings.groupby(["skill_key", "lang"], sort=False):
        pref = esco_prefs.get((key, lang))
        if pref is None:
            pref = group["raw_skill"].iloc[0]
            prefs.append({"skill_key": key, "label": pref, "lang": lang})
        alts += [{"skill_key": key, "label": s, "lang": lang} for s in group["raw_skill"] if s != pref]
    return pd.DataFrame(prefs), pd.DataFrame(alts).drop_duplicates()
