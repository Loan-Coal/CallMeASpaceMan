"""Coursera categories (10) and the crosswalk that hangs ESCO's skill groups on them.

Categories are Coursera's code list -> our skos:Concepts (scheme http://example.org/coursera/scheme/categories).
Granularity rule (iteration 9): keep the most precise structure (ESCO's group tree, official IRIs, untouched)
and hang the coarse one on it. A row of the hand-made area_crosswalk.csv says "this ESCO group falls under
this Coursera category"; it becomes  <ESCO group> skos:broadMatch <category>  (a mapping link between two
schemes: we never add skos:broader triples to ESCO's own concepts).
A child row (e.g. "S5.1 programming" -> computer-science) next to its parent's row ("S5" -> information-technology)
gives a second category: polyhierarchy.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from textnorm import slugify

LABEL_FIXES = {"DataScience": "Data Science"}  # the raw category has no space


def category_label(category: str) -> str:
    return LABEL_FIXES.get(category, category)


def category_key(category: str) -> str:
    return slugify(category_label(category))


def split_categories(cell: str) -> list[str]:
    return [c for c in cell.split("|") if c]


def category_table(courses: pd.DataFrame) -> pd.DataFrame:
    cats = sorted({c for cell in courses["category"] for c in split_categories(cell)})
    return pd.DataFrame({"category_key": [category_key(c) for c in cats], "label": [category_label(c) for c in cats]})


def course_category_table(courses: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame([{"kind": k, "name": n, "category_key": category_key(c)}
                         for k, n, cell in zip(courses["kind"], courses["name"], courses["category"])
                         for c in split_categories(cell)])


def load_crosswalk(path: Path, valid_categories: set[str], known_codes: set[str]) -> dict[str, str]:
    """ESCO group code -> category key. Fails fast on a typo in the hand-made file."""
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    bad_cat = set(table["area_key"]) - valid_categories
    bad_code = set(table["esco_code"]) - known_codes
    if bad_cat or bad_code:
        raise ValueError(f"crosswalk: unknown categories {bad_cat}, unknown ESCO codes {bad_code}")
    return dict(zip(table["esco_code"], table["area_key"]))


def group_category_rows(groups: list[dict], crosswalk: dict[str, str]) -> list[dict]:
    """One {uri, category} row per crosswalk entry (uri = the official ESCO group IRI)."""
    return [{"uri": g["uri"], "category": crosswalk[g["code"]]} for g in groups if g["code"] in crosswalk]
