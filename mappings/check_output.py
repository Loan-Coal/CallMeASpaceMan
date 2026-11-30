"""Check the RMLMapper output against two oracles.

Usage:  python mappings/check_output.py [output/coursera-esco.ttl]

1. model/target-example.ttl (written by hand BEFORE the mapping): every one of its triples must be in the output.
2. Counts recomputed from the clean CSV/JSON with pandas: what RML produced must equal what the data says
   (catches a wrong iterator, a wrong reference, or a join that silently matches nothing).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
from rdflib import Graph, Namespace, RDF

ROOT = Path(__file__).resolve().parent.parent
CLEAN = ROOT / "data" / "clean"
SCHEMA = Namespace("https://schema.org/")
SKOS = Namespace("http://www.w3.org/2004/02/skos/core#")
ESCO = Namespace("http://data.europa.eu/esco/model#")


def read(name: str) -> pd.DataFrame:
    return pd.read_csv(CLEAN / name, dtype=str, keep_default_na=False)


def expected() -> dict[str, int]:
    courses, skills, cs, cc = read("courses.csv"), read("skill.csv"), read("course_skill.csv"), read("course_category.csv")
    esco = json.loads((CLEAN / "esco_en.json").read_text(encoding="utf-8"))
    return {
        "schema:Course": len(courses),
        "schema:AggregateRating": len(read("rating.csv")),
        "schema:Organization": courses["provider_slug"].nunique(),
        "schema:teaches": len(cs),
        "schema:about": len(cc),
        "schema:educationalLevel": (courses["level"] != "").sum(),
        "skos:closeMatch (J2)": int(skills["exact_uris"].str.split().str.len().sum()),
        "skos:broadMatch": (skills["group_uri"] != "").sum(),
        "esco:Occupation": len(esco["occupations"]),
        "esco:Skill": len(esco["skills"]),
        "esco:relatedEssentialSkill": sum(len(o["essential"]) for o in esco["occupations"]),
        "esco:relatedOptionalSkill": sum(len(o["optional"]) for o in esco["occupations"]),
    }


def actual(g: Graph) -> dict[str, int]:
    count = lambda p, o=None: len(set(g.subjects(RDF.type, o))) if p is None else len(set(g.subject_objects(p)))
    return {
        "schema:Course": count(None, SCHEMA.Course),
        "schema:AggregateRating": count(None, SCHEMA.AggregateRating),
        "schema:Organization": count(None, SCHEMA.Organization),
        "schema:teaches": count(SCHEMA.teaches),
        "schema:about": count(SCHEMA.about),
        "schema:educationalLevel": count(SCHEMA.educationalLevel),
        "skos:closeMatch (J2)": count(SKOS.closeMatch),
        "skos:broadMatch": count(SKOS.broadMatch),
        "esco:Occupation": count(None, ESCO.Occupation),
        "esco:Skill": count(None, ESCO.Skill),
        "esco:relatedEssentialSkill": count(ESCO.relatedEssentialSkill),
        "esco:relatedOptionalSkill": count(ESCO.relatedOptionalSkill),
    }


def main() -> None:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "output" / "coursera-esco.ttl"
    g = Graph().parse(path)
    print(f"{path.name}: {len(g):,} distinct triples")
    ok = True
    exp, act = expected(), actual(g)
    for key in exp:
        flag = "OK " if exp[key] == act[key] else "BAD"
        ok &= flag == "OK "
        print(f"  [{flag}] {key:<28} expected {exp[key]:>8,}  got {act[key]:>8,}")
    target = Graph().parse(ROOT / "model" / "target-example.ttl")
    missing = [t for t in target if t not in g]
    print(f"  [{'OK ' if not missing else 'BAD'}] hand-written target: {len(target) - len(missing)}/{len(target)} triples found")
    for t in missing:
        print("        missing:", *(x.n3() for x in t))
    sys.exit(0 if ok and not missing else 1)


if __name__ == "__main__":
    main()
