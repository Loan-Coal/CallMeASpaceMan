"""Skill areas = the top concepts of our skill thesaurus.

Areas are OUR concepts, named after Coursera's 10 categories. Each source reaches them differently:
- Coursera skill -> the majority category of the courses that teach it (ties: all tied areas).
- ESCO skill     -> walk up ESCO's broader links to the NEAREST group listed in area_crosswalk.csv
                    (hand-made design table: ESCO group code -> our area). Nearest wins, so a row for
                    "S5.1 programming" overrides the row for its parent "S5 working with computers".
A skill known to both sources gets both (SKOS allows several broader concepts: polyhierarchy).
"""

from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

from textnorm import slugify

LABEL_FIXES = {"DataScience": "Data Science"}  # the raw category has no space


def area_label(category: str) -> str:
    return LABEL_FIXES.get(category, category)


def area_key(category: str) -> str:
    return slugify(area_label(category))


def split_categories(cell: str) -> list[str]:
    return [c for c in cell.split("|") if c]


def area_table(courses: pd.DataFrame) -> pd.DataFrame:
    cats = sorted({c for cell in courses["category"] for c in split_categories(cell)})
    return pd.DataFrame({"area_key": [area_key(c) for c in cats], "label": [area_label(c) for c in cats]})


def load_crosswalk(path: Path, valid_areas: set[str], known_codes: set[str]) -> dict[str, str]:
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    bad_area = set(table["area_key"]) - valid_areas
    bad_code = set(table["esco_code"]) - known_codes
    if bad_area or bad_code:
        raise ValueError(f"crosswalk: unknown areas {bad_area}, unknown ESCO codes {bad_code}")
    return dict(zip(table["esco_code"], table["area_key"]))


def esco_skill_areas(skills: list[dict], groups: list[dict], crosswalk: dict[str, str]) -> dict[str, set[str]]:
    broader = {n["uri"]: n["broader"] for n in skills + groups}
    area_of_group = {g["uri"]: crosswalk[g["code"]] for g in groups if g["code"] in crosswalk}
    return {s["uri"]: nearest_areas(s["uri"], broader, area_of_group) for s in skills}


def nearest_areas(start: str, broader: dict[str, list[str]], area_of_group: dict[str, str]) -> set[str]:
    """Breadth-first walk up the hierarchy; return the areas found at the first level that has any."""
    frontier, seen = [start], {start}
    while frontier:
        parents = [p for node in frontier for p in broader.get(node, []) if p not in seen]
        hits = {area_of_group[p] for p in parents if p in area_of_group}
        if hits:
            return hits
        seen.update(parents)
        frontier = parents
    return set()


def coursera_skill_areas(course_skill: pd.DataFrame, courses: pd.DataFrame) -> dict[str, set[str]]:
    cats = {(k, n): split_categories(c) for k, n, c in zip(courses["kind"], courses["name"], courses["category"])}
    counts: dict[str, Counter] = defaultdict(Counter)
    for kind, name, key in zip(course_skill["kind"], course_skill["name"], course_skill["skill_key"]):
        counts[key].update(area_key(c) for c in cats.get((kind, name), []))
    return {key: {a for a, n in c.items() if n == max(c.values())} for key, c in counts.items() if c}
