"""Step D-prep — build the keys of OUR skill thesaurus and the RML-ready files for both sources.

Usage:  .venv/Scripts/python preprocess/build_thesaurus.py

Integration by construction: every skill IRI is .../id/skill/{key}. Both sources compute the key the
same way, so a skill known to both ends up as ONE node in the graph, carrying labels from both.
- ESCO skill    : key = slug of its preferred label (collisions get a suffix).
- Coursera skill: if its normalized name equals the normalized pref label of exactly one ESCO skill,
                  or else the normalized alt label of exactly one ESCO skill -> that skill's key (MERGE).
                  Ambiguous (several ESCO candidates) or no match -> its own key (precision first).
Labels: one skos:prefLabel per skill (ESCO's when ESCO knows the skill, else the most frequent Coursera
spelling); every other spelling becomes a skos:altLabel. Separate files, so RML can never emit two
prefLabels for one concept (SKOS integrity rule).
The ESCO-internal ids stay in the intermediate JSON only: the RML join turns them into our IRIs.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pandas as pd

from areas import area_table, coursera_skill_areas, esco_skill_areas, load_crosswalk, split_categories, area_key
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
        pref.setdefault(normalize(s["label"]), set()).add(s["uri"])
        for a in s["altLabels"]:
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


def resolve_coursera(raw: pd.DataFrame, skills: list[dict], esco_key: dict[str, str]) -> tuple[pd.DataFrame, Counter]:
    resolve = resolver(skills)
    norms = sorted(raw["norm_skill"].unique())
    results = {n: resolve(n) for n in norms}
    own = [n for n in norms if results[n][0] is None]
    spelling = raw.groupby("norm_skill")["raw_skill"].agg(lambda s: Counter(s).most_common(1)[0][0])
    own_key = unique_keys(own, [spelling[n] for n in own], taken=set(esco_key.values()))
    key_of = {n: esco_key[results[n][0]] if results[n][0] else own_key[n] for n in norms}
    out = raw.assign(skill_key=raw["norm_skill"].map(key_of),
                     source=raw["norm_skill"].map(lambda n: "esco" if results[n][0] else "own"))
    return out, Counter(kind for _, kind in results.values())


def coursera_label_files(cs: pd.DataFrame, esco_pref: dict[str, str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    spellings = cs.groupby("skill_key")["raw_skill"].agg(lambda s: Counter(s).most_common())
    pref_rows, alt_rows = [], []
    for key, ranked in spellings.items():
        pref = esco_pref.get(key) or ranked[0][0]
        if key not in esco_pref:
            pref_rows.append({"skill_key": key, "pref_label": pref})
        alt_rows += [{"skill_key": key, "alt_label": s} for s, _ in ranked if s != pref]
    return pd.DataFrame(pref_rows), pd.DataFrame(alt_rows).drop_duplicates()


def long_table(mapping: dict[str, set[str]], cols: tuple[str, str]) -> pd.DataFrame:
    return pd.DataFrame([{cols[0]: k, cols[1]: v} for k, vs in sorted(mapping.items()) for v in sorted(vs)])


def esco_json(esco: dict, esco_key: dict[str, str], areas: dict[str, set[str]]) -> dict:
    jobs_key = unique_keys([o["uri"] for o in esco["occupations"]], [o["label"] for o in esco["occupations"]])
    skills = [{"id": local_id(s["uri"]), "key": esco_key[s["uri"]], "label": s["label"],
               "altLabels": [a for a in s["altLabels"] if a != s["label"]], "areas": sorted(areas[s["uri"]])}
              for s in esco["skills"]]
    jobs = [{"key": jobs_key[o["uri"]], "label": o["label"],
             "altLabels": [a for a in o["altLabels"] if a != o["label"]]} for o in esco["occupations"]]

    def reqs(kind: str) -> list[dict]:
        return [{"job": jobs_key[o["uri"]], "skill_id": local_id(u)} for o in esco["occupations"] for u in o[kind]]

    return {"skills": skills, "jobs": jobs, "essential": reqs("essential"), "optional": reqs("optional")}


def write_csv(df: pd.DataFrame, name: str) -> None:
    df.to_csv(CLEAN / name, index=False)


def main() -> None:
    esco = json.loads((CLEAN / "esco_en.json").read_text(encoding="utf-8"))
    courses = pd.read_csv(CLEAN / "courses.csv", dtype=str, keep_default_na=False)
    raw = pd.read_csv(CLEAN / "course_skill_raw.csv", dtype=str, keep_default_na=False)

    areas = area_table(courses)
    crosswalk = load_crosswalk(CROSSWALK, set(areas["area_key"]), {g["code"] for g in esco["groups"]})
    esco_key = unique_keys([s["uri"] for s in esco["skills"]], [s["label"] for s in esco["skills"]])
    esco_areas = esco_skill_areas(esco["skills"], esco["groups"], crosswalk)

    cs, match_kinds = resolve_coursera(raw, esco["skills"], esco_key)
    esco_pref = {esco_key[s["uri"]]: s["label"] for s in esco["skills"]}
    pref, alt = coursera_label_files(cs, esco_pref)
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
    (CLEAN / "esco_mapped.json").write_text(json.dumps(esco_json(esco, esco_key, esco_areas), ensure_ascii=False, indent=1),
                                            encoding="utf-8")
    report(esco, esco_key, esco_areas, cs, match_kinds, c_areas)


def report(esco, esco_key, esco_areas, cs, match_kinds, c_areas) -> None:
    keys_esco, keys_coursera = set(esco_key.values()), set(cs["skill_key"])
    print(f"Coursera distinct skills by resolution: {dict(match_kinds)}")
    print(f"thesaurus skills: {len(keys_esco | keys_coursera):,}  (ESCO {len(keys_esco):,}, Coursera {len(keys_coursera):,}, "
          f"MERGED in both {len(keys_esco & keys_coursera):,})")
    print(f"ESCO skills without area: {sum(not a for a in esco_areas.values()):,} / {len(esco_areas):,}; "
          f"with >1 area: {sum(len(a) > 1 for a in esco_areas.values()):,}")
    print(f"Coursera skills with an area: {len(c_areas):,} / {len(keys_coursera):,}")
    print(f"ESCO area distribution: {Counter(a for s in esco_areas.values() for a in s).most_common()}")


if __name__ == "__main__":
    main()
