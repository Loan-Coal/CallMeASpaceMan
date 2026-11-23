"""Skill areas = the top concepts of our skill thesaurus.

Areas are OUR concepts, named after Coursera's 10 categories (the COARSEST structure of the two sources).
Granularity rule (iteration 9): keep the most precise structure, hang the coarse one on its upper nodes.
- ESCO's 4-level group tree is KEPT (groups become our cmas:SkillGroup concepts); each row of the hand-made
  area_crosswalk.csv puts one ESCO group under one of our areas (group skos:broader area).
  A child row (e.g. "S5.1 programming" -> computer-science) adds a second parent next to the inherited one
  ("S5 working with computers" -> information-technology): SKOS polyhierarchy.
- Coursera skill -> the majority category of the courses that teach it (ties: all tied areas): a coarse
  source linked to a coarse parent.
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
    """Nearest area(s) of each ESCO skill — used only to CHECK that every skill reaches an area."""
    broader = {n["uri"]: n["broader"] for n in skills + groups}
    area_of_group = {g["uri"]: crosswalk[g["code"]] for g in groups if g["code"] in crosswalk}
    return {s["uri"]: nearest_areas(s["uri"], broader, area_of_group) for s in skills}


def group_area_rows(groups: list[dict], crosswalk: dict[str, str], group_key: dict[str, str]) -> list[dict]:
    """One {key, area} row per crosswalk entry: the ESCO group (our concept) goes under our area."""
    return [{"key": group_key[g["uri"]], "area": crosswalk[g["code"]]}
            for g in groups if g["code"] in crosswalk and g["uri"] in group_key]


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
