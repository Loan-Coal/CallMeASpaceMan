"""Recompute the answers of the 3 competency questions WITHOUT RDF (pandas on the clean files),
to check that the SPARQL queries and the graph give the right numbers.

Usage:  python queries/verify_results.py
Compare its output with results/cq*.csv (produced by Corese).
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import pandas as pd

CLEAN = Path(__file__).resolve().parent.parent / "data" / "clean"
read = lambda n: pd.read_csv(CLEAN / n, dtype=str, keep_default_na=False)

courses, rating, cs, skills = read("courses.csv"), read("rating.csv"), read("course_skill.csv"), read("skill.csv")
esco = json.loads((CLEAN / "esco_en.json").read_text(encoding="utf-8"))
courses["course"] = courses["kind"] + "/" + courses["name"]
cs["course"] = cs["kind"] + "/" + cs["name"]
rating["course"] = rating["kind"] + "/" + rating["name"]
close = skills.assign(esco=skills["exact_uris"].str.split()).explode("esco").dropna(subset=["esco"])
course_esco = cs.merge(close[["skill_id", "esco"]], on="skill_id")[["course", "esco"]].drop_duplicates()
label = {s["uri"]: s["label"] for s in esco["skills"]} | {g["uri"]: g["label"] for g in esco["groups"]}
occ = {o["label"]: o for o in esco["occupations"]}

# CQ1: courses ranked by the number of "data analyst" essential skills they teach
essential = set(occ["data analyst"]["essential"])
cq1 = (course_esco[course_esco["esco"].isin(essential)].groupby("course").size().rename("taught")
       .reset_index().merge(courses[["course", "title"]]).merge(rating[["course", "rating"]], how="left"))
cq1["rating"] = pd.to_numeric(cq1["rating"])
print("CQ1 top 10:\n", cq1.sort_values(["taught", "rating"], ascending=False).head(10)[["title", "taught", "rating"]].to_string(index=False))

# CQ2: occupations ranked by essential skills taught by beginner courses rated >= 4.5
good = courses.merge(rating, on="course")
good = set(good[(good["level"] == "beginner") & (pd.to_numeric(good["rating"]) >= 4.5)]["course"])
taught = course_esco[course_esco["course"].isin(good)]
rows = []
for o in esco["occupations"]:
    hit = taught[taught["esco"].isin(set(o["essential"]))]
    if len(hit):
        rows.append((o["label"], hit["esco"].nunique(), len(o["essential"]), hit["course"].nunique()))
cq2 = pd.DataFrame(rows, columns=["job", "covered", "essential", "courses"])
print("\nCQ2 top 10:\n", cq2.sort_values("covered", ascending=False).head(10).to_string(index=False))

# CQ3: courses per second-level area of the skills hierarchy (closeMatch + broader+, or broadMatch + broader*)
parents = {n["uri"]: n["broader"] for n in esco["skills"] + esco["groups"]}
def ancestors(uri: str, include_self: bool) -> set[str]:
    seen, todo = set(), list(parents.get(uri, []))
    while todo:
        x = todo.pop()
        if x not in seen:
            seen.add(x)
            todo += parents.get(x, [])
    return seen | ({uri} if include_self else set())
roots = {g["uri"] for g in esco["groups"] if not g["broader"]}
areas = {g["uri"] for g in esco["groups"] if set(g["broader"]) & roots}
skill_areas = defaultdict(set)
for _, s in skills.iterrows():
    for u in s["exact_uris"].split():
        skill_areas[s["skill_id"]] |= ancestors(u, include_self=False) & areas
    if s["group_uri"]:
        skill_areas[s["skill_id"]] |= ancestors(s["group_uri"], include_self=True) & areas
count = defaultdict(set)
for _, r in cs.iterrows():
    for a in skill_areas.get(r["skill_id"], ()):
        count[a].add(r["course"])
cq3 = sorted(((label[a], len(c)) for a, c in count.items()), key=lambda x: -x[1])[:15]
print("\nCQ3 top 15:\n", pd.DataFrame(cq3, columns=["area", "courses"]).to_string(index=False))
