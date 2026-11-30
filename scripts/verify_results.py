"""Recompute the answers of the 4 competency questions WITHOUT RDF (plain Python on data/clean/) and compare
them with the SPARQL results in queries/results/ (idea from V1_Ouss's queries/verify_results.py).

Usage:  .venv/Scripts/python scripts/verify_results.py      (also run as the last step of build.py)

Same definitions as the queries:
- a course COVERS an ESCO skill s if a skill it teaches has a closeMatch/broadMatch link to e and s is e or
  above it (skos:broader*). Fuzzy links (relatedMatch) never count.
- an ESCO skill reaches a category through a group above it (broader+) that the crosswalk maps to it.
Rows cut by LIMIT may tie: we compare the ranking scores and require every returned row to be a correct one.
"""

from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLEAN = ROOT / "data" / "clean"
RESULTS = ROOT / "queries" / "results"
JOB = "data analyst"


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def read_json(name: str) -> dict:
    return json.loads((CLEAN / name).read_text(encoding="utf-8"))


def sparql_round(x: float) -> int:
    return math.floor(x + 0.5)     # SPARQL ROUND: ties toward positive infinity (Python's round() is banker's)


def num(value: str) -> float:
    return float(value) if value else float("nan")


@dataclass(frozen=True)
class Data:
    courses: dict[str, dict]           # "kind/name" -> course row
    covers: dict[str, frozenset]       # course -> ESCO skills and groups it covers
    categories: dict[str, set[str]]    # course -> category keys
    taught: dict[str, set[str]]        # course -> Coursera skill keys
    linked: frozenset                  # Coursera skill keys with a closeMatch/broadMatch link
    parents: dict[str, list[str]]      # ESCO skill/group -> broader
    groups: frozenset
    skills: frozenset
    group_categories: dict[str, set[str]]
    jobs: dict[str, dict]              # uri -> {essential, optional}
    en: dict[str, str]                 # uri -> English pref label
    category_label: dict[str, str]


def ancestors(uri: str, parents: dict[str, list[str]], memo: dict[str, frozenset]) -> frozenset:
    """Strict ancestors (broader+). The ESCO hierarchy is acyclic."""
    if uri not in memo:
        out = set()
        for p in parents.get(uri, []):
            out |= {p} | ancestors(p, parents, memo)
        memo[uri] = frozenset(out)
    return memo[uri]


@lru_cache(maxsize=1)
def load() -> Data:
    jg, sk = read_json("esco_jobs_groups.json"), read_json("esco_skills.json")
    parents = {n["uri"]: n["broader"] for n in sk["skills"] + jg["groups"]}
    memo: dict[str, frozenset] = {}
    links = defaultdict(set)
    for r in read_csv(CLEAN / "expected_links.csv"):    # = what J2 produced (checked by checks.py)
        links[r["skill_key"]].add(r["uri"])
    courses = {f"{c['kind']}/{c['name']}": c for c in read_csv(CLEAN / "courses.csv")}
    taught, covers = defaultdict(set), {}
    for r in read_csv(CLEAN / "course_skill.csv"):
        taught[f"{r['kind']}/{r['name']}"].add(r["skill_key"])
    for course, keys in taught.items():
        escos = {e for k in keys for e in links.get(k, ())}
        covers[course] = frozenset(escos | {a for e in escos for a in ancestors(e, parents, memo)})
    categories = defaultdict(set)
    for r in read_csv(CLEAN / "course_category.csv"):
        categories[f"{r['kind']}/{r['name']}"].add(r["category_key"])
    group_categories = defaultdict(set)
    for r in jg["groupCategories"]:
        group_categories[r["uri"]].add(r["category"])
    en = {r["uri"]: r["value"] for rows in (sk["skillPrefLabels"], jg["groupPrefLabels"], jg["jobPrefLabels"])
          for r in rows if r["lang"] == "en"}
    return Data(courses, covers, categories, taught, frozenset(links), parents,
                frozenset(g["uri"] for g in jg["groups"]), frozenset(s["uri"] for s in sk["skills"]),
                group_categories, {o["uri"]: o for o in jg["occupations"]}, en,
                {r["category_key"]: r["label"] for r in read_csv(CLEAN / "categories.csv")})


def job_uri(d: Data, label: str) -> str:
    return next(u for u, o in d.jobs.items() if d.en.get(u) == label)


def cq1(d: Data) -> list[tuple[str, tuple[int, int, int]]]:
    """One (title, (score, essential, optional)) per course: a title can belong to two courses (two kinds)."""
    job = d.jobs[job_uri(d, JOB)]
    ess, opt = set(job["essential"]), set(job["optional"])
    out = []
    for course, cov in d.covers.items():
        e, o = len(cov & ess), len(cov & opt)
        if e or o:
            out.append((d.courses[course]["title"], (2 * e + o, e, o)))
    return out


def check_cq1(d: Data, rows: list[dict]) -> list[str]:
    per_course = cq1(d)
    expected = defaultdict(set)
    for title, scores in per_course:
        expected[title].add(scores)
    errors = [f"{r['title']}: SPARQL {r['score']}/{r['essentialCovered']}/{r['optionalCovered']}, "
              f"Python {expected.get(r['title'])}"
              for r in rows if (int(r["score"]), int(r["essentialCovered"]), int(r["optionalCovered"]))
              not in expected.get(r["title"], set())]
    top = sorted((s[0] for _, s in per_course), reverse=True)[:len(rows)]
    if [int(r["score"]) for r in rows] != top:
        errors.append(f"ranking scores differ: SPARQL {[r['score'] for r in rows]}, Python {top}")
    return errors


def global_cover(d: Data) -> frozenset:
    return frozenset().union(*d.covers.values())


def cq2(d: Data) -> dict[tuple[str, str], tuple[int, set[str]]]:
    job = d.jobs[job_uri(d, JOB)]
    covered = global_cover(d)
    gaps = [(s, g) for s in job["essential"] if s not in covered for g in d.parents.get(s, []) if g in d.groups]
    beginner = {c: cov & d.groups for c, cov in d.covers.items() if d.courses[c]["level"] == "beginner"}
    out = {}
    for s, g in gaps:
        titles = {d.courses[c]["title"] for c, gs in beginner.items() if g in gs}
        if titles:
            out[(d.en[s], d.en[g])] = (len({c for c, gs in beginner.items() if g in gs}), titles)
    return out


def check_cq2(d: Data, rows: list[dict]) -> list[str]:
    expected = cq2(d)
    got = {(r["gapSkill"], r["group"]): r for r in rows}
    errors = [f"rows differ: only SPARQL {sorted(set(got) - set(expected))}, only Python {sorted(set(expected) - set(got))}"] \
        if set(got) != set(expected) else []
    for key in set(got) & set(expected):
        n, titles = expected[key]
        if int(got[key]["beginnerCourses"]) != n or got[key]["exampleCourse"] not in titles:
            errors.append(f"{key}: SPARQL {got[key]['beginnerCourses']} / {got[key]['exampleCourse']!r}, Python {n}")
    return errors


def reaches(d: Data, s: str, memo: dict) -> set[str]:
    return {c for g in ancestors(s, d.parents, memo) for c in d.group_categories.get(g, ())}


def cq3(d: Data) -> dict[str, tuple]:
    memo: dict[str, frozenset] = {}
    required = {s for o in d.jobs.values() for s in o["essential"]}
    covered = global_cover(d)
    req, cov, taught, linked = (defaultdict(set) for _ in range(4))
    for s in required:
        for c in reaches(d, s, memo):
            req[c].add(s)
            if s in covered:
                cov[c].add(s)
    for course, cats in d.categories.items():
        for c in cats:
            taught[c] |= d.taught.get(course, set())
            linked[c] |= d.taught.get(course, set()) & d.linked
    return {d.category_label[c]: (len(req[c]), len(taught[c]), len(cov[c]),
                                  sparql_round(100 * len(cov[c]) / len(req[c])), len(linked[c]))
            for c in req if taught[c]}


def check_cq3(d: Data, rows: list[dict]) -> list[str]:
    expected = cq3(d)
    got = {r["category"]: (int(r["required"]), int(r["taught"]), int(r["requiredAndCovered"] or 0),
                           int(num(r["coveragePct"])), int(r["linkedSkills"] or 0)) for r in rows}
    return [f"{c}: SPARQL {got.get(c)}, Python {expected.get(c)}"
            for c in sorted(set(got) | set(expected)) if got.get(c) != expected.get(c)]


def cq4(d: Data) -> list[tuple]:
    good = [c for c, row in d.courses.items()
            if row["level"] == "beginner" and row["rating"] and float(row["rating"]) >= 4.5]
    pairs = {c: d.covers.get(c, frozenset()) & d.skills for c in good}
    out = []
    for uri, o in d.jobs.items():
        ess = set(o["essential"])
        hit = {c: pairs[c] & ess for c in good}
        covered = set().union(*hit.values()) if hit else set()
        if covered:
            out.append((d.en[uri], len(covered), len(ess), sparql_round(100 * len(covered) / len(ess)),
                        sum(1 for h in hit.values() if h)))
    return sorted(out, key=lambda r: (-r[1], -r[3], r[0]))


def check_cq4(d: Data, rows: list[dict]) -> list[str]:
    expected = cq4(d)[:len(rows)]
    got = [(r["job"], int(r["covered"]), int(r["essential"]), int(num(r["percentCovered"])), int(r["courses"]))
           for r in rows]
    return [] if got == expected else [f"SPARQL {got[:3]}..., Python {expected[:3]}..."]


CHECKS = (("cq1_recommend", check_cq1), ("cq2_same_group", check_cq2),
          ("cq3_area_coverage", check_cq3), ("cq4_beginner_jobs", check_cq4))


def verify() -> bool:
    print("\n=== answers recomputed without RDF")
    data, ok = load(), True
    for name, check in CHECKS:
        errors = check(data, read_csv(RESULTS / f"{name}.csv"))
        ok &= not errors
        print(f"  [{'PASS' if not errors else 'FAIL'}] {name}" + "".join(f"\n      {e}" for e in errors[:5]))
    return ok


if __name__ == "__main__":
    raise SystemExit(0 if verify() else 1)
