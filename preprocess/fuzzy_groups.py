"""Weak link: Coursera skill -> ESCO skill GROUP by fuzzy label match (from V1_Ouss).

Only for Coursera skills with NO exact match (neither pref nor alt label of any ESCO skill, any language).
Algorithm as in V1_Ouss: rapidfuzz WRatio >= 90 between the normalized skill and the normalized English
labels of all ESCO groups (roots included).
Measured precision: ~9/20 correct (sampled on both branches). WRatio scores a substring hit at 90
("list" vs "listening and asking questions"), so most links are partial-word matches, and 52 hit the
top-level groups "skills" / "knowledge". Hence a WEAK link, skos:relatedMatch: the queries' "covers" logic
follows closeMatch / broadMatch only, so a wrong fuzzy link never counts as coverage.
"""

from __future__ import annotations

import pandas as pd
from rapidfuzz import fuzz, process

from textnorm import normalize

THRESHOLD = 90
COLUMNS = ["skill_key", "group_uri", "group_label", "score"]


def group_choices(groups: list[dict]) -> dict[str, str]:
    """normalized English group label -> ESCO group uri (as in V1_Ouss: a duplicate label keeps the last group)."""
    return {normalize(g["label"]): g["uri"] for g in groups}


def best_group(norm: str, choices: dict[str, str], threshold: int = THRESHOLD) -> tuple[str, str, int] | None:
    """(group uri, matched label, score) or None."""
    hit = process.extractOne(norm, list(choices), scorer=fuzz.WRatio, score_cutoff=threshold)
    return (choices[hit[0]], hit[0], round(hit[1])) if hit else None


def fuzzy_group_rows(unmatched: dict[str, str], groups: list[dict]) -> pd.DataFrame:
    """unmatched: normalized skill -> our skill key. One row per skill that gets a fuzzy group."""
    choices = group_choices(groups)
    rows = []
    for norm, skill_key in sorted(unmatched.items()):
        hit = best_group(norm, choices)
        if hit:
            rows.append(dict(zip(COLUMNS, (skill_key, *hit))))
    return pd.DataFrame(rows, columns=COLUMNS)
