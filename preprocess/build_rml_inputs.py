"""Step C — build the RML inputs of the combined model (V1_Ouss's model + v1_Lohann's multilingual matching).

Usage:  .venv/Scripts/python preprocess/build_rml_inputs.py

Model (decision 30/11): ESCO keeps its official IRIs and ontology. A Coursera skill is OUR skos:Concept,
LINKED to ESCO, never merged with it:
- skos:closeMatch   : normalized label == normalized PREF label of exactly one ESCO skill (any language).
                      closeMatch, not exactMatch: exactMatch is transitive.
- skos:broadMatch   : otherwise, == normalized ALT label of exactly one ESCO skill. ESCO alt labels mix
                      synonyms with narrower terms ('Bash' is an alt label of 'computer programming').
- skos:relatedMatch : no exact match at all -> fuzzy match to an ESCO skill group (weak, fuzzy_groups.py).
- ambiguous (several ESCO candidates) -> no link (precision first).
The two exact links are produced by the RML join J2 (coursera.rml.ttl): child = EVERY Coursera skill,
parent = the ESCO label index written here. The index keeps only labels that identify ONE ESCO skill, and leaves
out alt labels that are also a pref label, so the join over all skills applies the rules above by itself.
expected_links.csv = the same rules computed in Python: the oracle the join is checked against (checks.py).
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pandas as pd

from categories import (category_table, course_category_table, group_category_rows, load_crosswalk)
from fuzzy_groups import fuzzy_group_rows
from labels import coursera_label_rows, esco_label_rows
from textnorm import normalize, slugify

ROOT = Path(__file__).resolve().parent.parent
CLEAN = ROOT / "data" / "clean"
CROSSWALK = ROOT / "preprocess" / "area_crosswalk.csv"

Index = dict[str, set[str]]   # normalized label -> ESCO skill uris


def label_indexes(skills: list[dict]) -> tuple[Index, Index]:
    pref: Index = {}
    alt: Index = {}
    for s in skills:
        for forms in s["labels"].values():
            pref.setdefault(normalize(forms["pref"]), set()).add(s["uri"])
            for a in forms["alt"]:
                alt.setdefault(normalize(a), set()).add(s["uri"])
    return pref, alt


def join_parents(pref: Index, alt: Index) -> tuple[list[dict], list[dict]]:
    """Parent rows of J2: {uri, norm} for unambiguous labels only."""
    pref_rows = [{"uri": next(iter(u)), "norm": n} for n, u in sorted(pref.items()) if n and len(u) == 1]
    alt_rows = [{"uri": next(iter(u)), "norm": n} for n, u in sorted(alt.items())
                if n and len(u) == 1 and n not in pref]
    return pref_rows, alt_rows


def resolve(norm: str, pref: Index, alt: Index) -> tuple[str | None, str]:
    """(ESCO uri, kind): kind in pref | alt | ambiguous | none. Same rules as the join parents above."""
    for index, kind in ((pref, "pref"), (alt, "alt")):
        candidates = index.get(norm, set())
        if len(candidates) == 1:
            return next(iter(candidates)), kind
        if len(candidates) > 1:
            return None, "ambiguous"
    return None, "none"


def unique_keys(ids: list[str], labels: list[str]) -> dict[str, str]:
    """id -> slug key; a slug already used gets '-2', '-3'... (deterministic: ids sorted)."""
    used, out = set(), {}
    for ident, label in sorted(zip(ids, labels)):
        base = slugify(label) or "x"
        key, n = base, 1
        while key in used:
            n += 1
            key = f"{base}-{n}"
        used.add(key)
        out[ident] = key
    return out


def coursera_skills(raw: pd.DataFrame, pref: Index, alt: Index) -> tuple[pd.DataFrame, pd.DataFrame, Counter, dict]:
    """Returns (course-skill rows with skill_key, expected exact links, resolution counts, unmatched norm -> key)."""
    norms = sorted(raw["norm_skill"].unique())
    spelling = raw.groupby("norm_skill")["raw_skill"].agg(lambda s: Counter(s).most_common(1)[0][0])
    key_of = unique_keys(norms, [spelling[n] for n in norms])
    results = {n: resolve(n, pref, alt) for n in norms}
    link_type = {"pref": "closeMatch", "alt": "broadMatch"}
    expected = pd.DataFrame([{"skill_key": key_of[n], "link": link_type[kind], "uri": uri}
                             for n, (uri, kind) in results.items() if kind in link_type],
                            columns=["skill_key", "link", "uri"])
    unmatched = {n: key_of[n] for n, (_, kind) in results.items() if kind == "none"}
    out = raw.assign(skill_key=raw["norm_skill"].map(key_of))
    return out, expected, Counter(kind for _, kind in results.values()), unmatched


def esco_files(esco: dict, crosswalk: dict[str, str], pref: Index, alt: Index) -> dict[str, dict]:
    """ESCO, official IRIs kept, as 3 JSON files (each < 30 MB: GitHub warns above 50 MB).
    Flat label rows (value + lang in one record, for rml:languageMap)."""
    skill_pref, skill_alt = esco_label_rows(esco["skills"])
    group_pref, group_alt = esco_label_rows(esco["groups"])
    job_pref, job_alt = esco_label_rows(esco["occupations"])
    pref_index, alt_index = join_parents(pref, alt)
    return {
        "esco_jobs_groups.json": {
            "occupations": [{"uri": o["uri"], "essential": o["essential"], "optional": o["optional"]}
                            for o in esco["occupations"]],
            "jobPrefLabels": job_pref, "jobAltLabels": job_alt,
            "groups": [{"uri": g["uri"], "code": g["code"], "broader": g["broader"]} for g in esco["groups"]],
            "groupPrefLabels": group_pref, "groupAltLabels": group_alt,
            "groupCategories": group_category_rows(esco["groups"], crosswalk)},
        "esco_skills.json": {
            "skills": [{"uri": s["uri"], "skillType": s["skillType"], "broader": s["broader"]} for s in esco["skills"]],
            "skillPrefLabels": skill_pref, "skillAltLabels": skill_alt},
        "esco_label_index.json": {"skillPrefIndex": pref_index, "skillAltIndex": alt_index},
    }


def write_csv(df: pd.DataFrame, name: str) -> None:
    df.to_csv(CLEAN / name, index=False)


def main() -> None:
    esco = json.loads((CLEAN / "esco_extract.json").read_text(encoding="utf-8"))
    courses = pd.read_csv(CLEAN / "courses.csv", dtype=str, keep_default_na=False)
    raw = pd.read_csv(CLEAN / "course_skill_raw.csv", dtype=str, keep_default_na=False)

    categories = category_table(courses)
    crosswalk = load_crosswalk(CROSSWALK, set(categories["category_key"]), {g["code"] for g in esco["groups"]})
    pref, alt = label_indexes(esco["skills"])
    cs, expected, kinds, unmatched = coursera_skills(raw, pref, alt)
    fuzzy = fuzzy_group_rows(unmatched, esco["groups"])
    label_pref, label_alt = coursera_label_rows(cs)
    rated = courses[courses["rating"] != ""][["kind", "name", "rating", "reviews"]]

    write_csv(categories, "categories.csv")
    write_csv(course_category_table(courses), "course_category.csv")
    write_csv(rated, "rating.csv")
    write_csv(cs[["kind", "name", "skill_key"]].drop_duplicates(), "course_skill.csv")
    write_csv(cs[["skill_key", "norm_skill"]].drop_duplicates(), "coursera_skill.csv")
    write_csv(label_pref, "coursera_skill_pref.csv")
    write_csv(label_alt, "coursera_skill_alt.csv")
    write_csv(fuzzy, "coursera_skill_fuzzy_group.csv")
    write_csv(expected, "expected_links.csv")
    for name, content in esco_files(esco, crosswalk, pref, alt).items():
        (CLEAN / name).write_text(json.dumps(content, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    report(cs, kinds, expected, fuzzy, unmatched, rated, label_pref)


def report(cs, kinds, expected, fuzzy, unmatched, rated, label_pref) -> None:
    print(f"Coursera distinct skills: {cs['skill_key'].nunique():,}; resolution: {dict(kinds)}")
    print(f"expected J2 links: {expected['link'].value_counts().to_dict()}")
    print(f"fuzzy weak links (skill -> ESCO group): {len(fuzzy):,} of {len(unmatched):,} unmatched skills")
    print(f"rated courses: {len(rated):,}")
    print(f"Coursera pref labels by language: {label_pref['lang'].value_counts().to_dict()}")


if __name__ == "__main__":
    main()
