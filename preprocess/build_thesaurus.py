"""Step D-prep — build the keys of OUR skill thesaurus and the RML-ready files for both sources.

Usage:  .venv/Scripts/python preprocess/build_thesaurus.py

Integration by construction: every skill IRI is .../id/skill/{key}. Both sources compute the key the
same way, so a skill known to both ends up as ONE node in the graph, carrying labels from both.
- ESCO skill    : key = slug of its preferred label (collisions get a suffix).
- Coursera skill: normalized name == normalized PREF label of exactly one ESCO skill -> that skill's key (MERGE).
                  == normalized ALT label of exactly one ESCO skill -> its OWN key + skos:broader to that skill.
                  (Decision 23/11: ESCO alt labels mix synonyms with narrower terms — 'Bash' is an alt label of
                   'computer programming' — so an alt match is a hierarchy link, not an identity.)
                  Ambiguous (several ESCO candidates) or no match -> its own key, no link (precision first).
Matching uses ESCO labels in every thesaurus language (a Spanish Coursera skill can match ESCO's Spanish label).
Labels: multilingual, one skos:prefLabel per language (see labels.py). Separate pref/alt files, so RML can
never emit two prefLabels for one concept and language (SKOS integrity rule).
ESCO-internal ids stay in the intermediate files only: the RML join (Coursera narrower skill -> ESCO skill)
turns them into our IRIs; they are never output.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pandas as pd

from areas import (area_key, area_table, coursera_skill_areas, esco_skill_areas, group_area_rows, load_crosswalk,
                   split_categories)
from esco_tree import group_keys, hierarchy_rows
from labels import coursera_label_rows, esco_label_rows
from textnorm import normalize, slugify

ROOT = Path(__file__).resolve().parent.parent
CLEAN = ROOT / "data" / "clean"
CROSSWALK = ROOT / "preprocess" / "area_crosswalk.csv"


def local_id(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


def unique_keys(ids: list[str], labels: list[str], taken: set[str] = frozenset()) -> dict[str, str]:
    """id -> slug key; a slug already used gets '-2', '-3'... (deterministic: ids sorted)."""
    used, out = set(taken), {}
    for ident, label in sorted(zip(ids, labels)):
        base = slugify(label) or "x"
        key, n = base, 1
        while key in used:
            n += 1
            key = f"{base}-{n}"
        used.add(key)
        out[ident] = key
    return out


def resolver(skills: list[dict]):
    pref, alt = {}, {}
    for s in skills:
        for forms in s["labels"].values():
            pref.setdefault(normalize(forms["pref"]), set()).add(s["uri"])
            for a in forms["alt"]:
                alt.setdefault(normalize(a), set()).add(s["uri"])

    def resolve(norm: str) -> tuple[str | None, str]:
        for index, kind in ((pref, "pref"), (alt, "alt")):
            candidates = index.get(norm, set())
            if len(candidates) == 1:
                return next(iter(candidates)), kind
            if len(candidates) > 1:
                return None, "ambiguous"
        return None, "none"

    return resolve


def resolve_coursera(raw: pd.DataFrame, skills: list[dict], esco_key: dict[str, str]
                     ) -> tuple[pd.DataFrame, pd.DataFrame, Counter]:
    """Returns (course-skill rows with skill_key, narrower->broader links for alt matches, resolution counts)."""
    resolve = resolver(skills)
    norms = sorted(raw["norm_skill"].unique())
    results = {n: resolve(n) for n in norms}
    merged = {n: esco_key[uri] for n, (uri, kind) in results.items() if kind == "pref"}
    own = [n for n in norms if n not in merged]
    spelling = raw.groupby("norm_skill")["raw_skill"].agg(lambda s: Counter(s).most_common(1)[0][0])
    own_key = unique_keys(own, [spelling[n] for n in own], taken=set(esco_key.values()))
    key_of = merged | own_key
    # broader_id = ESCO-internal id: resolved to our IRI by the RML join in coursera.rml.ttl (CSV <-> JSON)
    broader = pd.DataFrame([{"skill_key": own_key[n], "broader_id": local_id(uri)}
                            for n, (uri, kind) in results.items() if kind == "alt"])
    out = raw.assign(skill_key=raw["norm_skill"].map(key_of))
    return out, broader, Counter(kind for _, kind in results.values())


def long_table(mapping: dict[str, set[str]], cols: tuple[str, str]) -> pd.DataFrame:
    return pd.DataFrame([{cols[0]: k, cols[1]: v} for k, vs in sorted(mapping.items()) for v in sorted(vs)])


def esco_json(esco: dict, esco_key: dict[str, str], crosswalk: dict[str, str]) -> dict:
    jobs_key = unique_keys([o["uri"] for o in esco["occupations"]], [o["label"] for o in esco["occupations"]])
    group_key = group_keys(esco["groups"])
    kept_groups = [g for g in esco["groups"] if g["uri"] in group_key]
    skills = [{"id": local_id(s["uri"]), "key": esco_key[s["uri"]]} for s in esco["skills"]]
    jobs = [{"key": jobs_key[o["uri"]]} for o in esco["occupations"]]
    groups = [{"key": group_key[g["uri"]], "code": g["code"]} for g in kept_groups]
    skill_pref, skill_alt = esco_label_rows(esco["skills"], esco_key)
    group_pref, group_alt = esco_label_rows(kept_groups, group_key)
    job_pref, job_alt = esco_label_rows(esco["occupations"], jobs_key)

    def reqs(kind: str) -> list[dict]:
        # skill key resolved HERE, not by an RML join: measured 30 s per 1,000 rows (nested loop over
        # 13,939 skills) -> ~1 h for 126k requirements. See PROJECT.md iteration log #10.
        return [{"job": jobs_key[o["uri"]], "skill": esco_key[u]} for o in esco["occupations"] for u in o[kind]]

    return {"skills": skills, "skillPrefLabels": skill_pref, "skillAltLabels": skill_alt,
            "groups": groups, "groupPrefLabels": group_pref, "groupAltLabels": group_alt,
            "groupAreas": group_area_rows(kept_groups, crosswalk, group_key),
            **hierarchy_rows(esco["skills"], kept_groups, esco_key, group_key),
            "jobs": jobs, "jobPrefLabels": job_pref, "jobAltLabels": job_alt,
            "essential": reqs("essential"), "optional": reqs("optional")}


def write_csv(df: pd.DataFrame, name: str) -> None:
    df.to_csv(CLEAN / name, index=False)


def main() -> None:
    esco = json.loads((CLEAN / "esco_extract.json").read_text(encoding="utf-8"))
    courses = pd.read_csv(CLEAN / "courses.csv", dtype=str, keep_default_na=False)
    raw = pd.read_csv(CLEAN / "course_skill_raw.csv", dtype=str, keep_default_na=False)

    areas = area_table(courses)
    crosswalk = load_crosswalk(CROSSWALK, set(areas["area_key"]), {g["code"] for g in esco["groups"]})
    esco_key = unique_keys([s["uri"] for s in esco["skills"]], [s["label"] for s in esco["skills"]])
    esco_areas = esco_skill_areas(esco["skills"], esco["groups"], crosswalk)

    cs, skill_broader, match_kinds = resolve_coursera(raw, esco["skills"], esco_key)
    esco_prefs = {(esco_key[s["uri"]], lang): f["pref"] for s in esco["skills"] for lang, f in s["labels"].items()}
    pref, alt = coursera_label_rows(cs, esco_prefs)
    c_areas = coursera_skill_areas(cs, courses)
    course_area = pd.DataFrame([{"kind": k, "name": n, "area_key": area_key(c)}
                                for k, n, cell in zip(courses["kind"], courses["name"], courses["category"])
                                for c in split_categories(cell)])

    write_csv(areas, "areas.csv")
    write_csv(course_area, "course_area.csv")
    write_csv(cs[["kind", "name", "skill_key"]].drop_duplicates(), "course_skill.csv")
    write_csv(cs[["skill_key"]].drop_duplicates(), "coursera_skill.csv")
    write_csv(pref, "coursera_skill_pref.csv")
    write_csv(alt, "coursera_skill_alt.csv")
    write_csv(long_table(c_areas, ("skill_key", "area_key")), "coursera_skill_area.csv")
    write_csv(skill_broader, "coursera_skill_broader.csv")
    (CLEAN / "esco_mapped.json").write_text(json.dumps(esco_json(esco, esco_key, crosswalk), ensure_ascii=False, separators=(",", ":")),
                                            encoding="utf-8")
    report(esco_key, esco_areas, cs, match_kinds, c_areas, pref, alt)


def report(esco_key, esco_areas, cs, match_kinds, c_areas, pref, alt) -> None:
    keys_esco, keys_coursera = set(esco_key.values()), set(cs["skill_key"])
    print(f"Coursera distinct skills by resolution: {dict(match_kinds)}")
    print(f"thesaurus skills: {len(keys_esco | keys_coursera):,}  (ESCO {len(keys_esco):,}, Coursera {len(keys_coursera):,}, "
          f"MERGED in both {len(keys_esco & keys_coursera):,})")
    print(f"ESCO skills without area: {sum(not a for a in esco_areas.values()):,} / {len(esco_areas):,}; "
          f"with >1 area: {sum(len(a) > 1 for a in esco_areas.values()):,}")
    print(f"Coursera skills with an area: {len(c_areas):,} / {len(keys_coursera):,}; "
          f"alt matches -> narrower-than links: {match_kinds['alt']:,}")
    print(f"Coursera labels: pref {len(pref):,} by lang {pref['lang'].value_counts().to_dict()}; alt {len(alt):,}")
    print(f"ESCO area distribution: {Counter(a for s in esco_areas.values() for a in s).most_common()}")


if __name__ == "__main__":
    main()
