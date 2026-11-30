"""Quality checks on the generated graph — the 'check' step of the data -> schema -> check -> iterate cycle.

Each check returns (passed, detail). Expected values are recomputed from the clean CSV/JSON (never from the
graph), so the RML mappings are tested against what the data says they must produce: this catches a wrong
iterator, a wrong reference, or a join that silently matches nothing (count checks from V1_Ouss).
"""

from __future__ import annotations

import csv
import json
from functools import lru_cache
from pathlib import Path

import pyoxigraph as ox

ROOT = Path(__file__).resolve().parent.parent
CLEAN = ROOT / "data" / "clean"
EXAMPLE = ROOT / "model" / "target-example.ttl"
SKILL = "http://example.org/coursera/skill/"
SKOS = "http://www.w3.org/2004/02/skos/core#"
PREFIXES = """PREFIX schema: <https://schema.org/>
PREFIX skos:   <http://www.w3.org/2004/02/skos/core#>
PREFIX esco:   <http://data.europa.eu/esco/model#>
"""


def scalar(store: ox.Store, query: str) -> int:
    row = next(iter(store.query(PREFIXES + query)))
    return int(row[0].value)


def read_csv(name: str) -> list[dict]:
    with (CLEAN / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


@lru_cache(maxsize=None)
def read_json(name: str) -> dict:
    return json.loads((CLEAN / name).read_text(encoding="utf-8"))


def class_counts(store: ox.Store) -> dict[str, int]:
    q = "SELECT ?c (COUNT(?s) AS ?n) WHERE { ?s a ?c } GROUP BY ?c ORDER BY DESC(?n)"
    return {row["c"].value.rsplit("/", 1)[-1]: int(row["n"].value) for row in store.query(PREFIXES + q)}


def example_included(store: ox.Store) -> tuple[bool, str]:
    triples = list(ox.parse(path=str(EXAMPLE), format=ox.RdfFormat.TURTLE))
    missing = [t for t in triples if not any(store.quads_for_pattern(t.subject, t.predicate, t.object))]
    detail = f"{len(triples) - len(missing)}/{len(triples)} example triples found"
    return not missing, detail + "".join(f"\n      missing: {t}" for t in missing[:5])


def expected_counts() -> dict[str, int]:
    courses = read_csv("courses.csv")
    jobs = read_json("esco_jobs_groups.json")["occupations"]
    return {
        "schema:Course": len(courses),
        "schema:AggregateRating": len(read_csv("rating.csv")),
        "schema:Organization": len({c["provider_slug"] for c in courses if c["provider_slug"]}),
        "schema:teaches": len(read_csv("course_skill.csv")),
        "schema:about": len(read_csv("course_category.csv")),
        "schema:educationalLevel": sum(1 for c in courses if c["level"]),
        "skos:relatedMatch (fuzzy)": len(read_csv("coursera_skill_fuzzy_group.csv")),
        "esco:Occupation": len(jobs),
        "esco:Skill": len(read_json("esco_skills.json")["skills"]),
        "esco:relatedEssentialSkill": sum(len(o["essential"]) for o in jobs),
        "esco:relatedOptionalSkill": sum(len(o["optional"]) for o in jobs),
        "group skos:broadMatch category": len(read_json("esco_jobs_groups.json")["groupCategories"]),
    }


ACTUAL = {
    "schema:Course": "SELECT (COUNT(?s) AS ?n) WHERE { ?s a schema:Course }",
    "schema:AggregateRating": "SELECT (COUNT(?s) AS ?n) WHERE { ?s a schema:AggregateRating }",
    "schema:Organization": "SELECT (COUNT(?s) AS ?n) WHERE { ?s a schema:Organization }",
    "schema:teaches": "SELECT (COUNT(*) AS ?n) WHERE { ?s schema:teaches ?o }",
    "schema:about": "SELECT (COUNT(*) AS ?n) WHERE { ?s schema:about ?o }",
    "schema:educationalLevel": "SELECT (COUNT(*) AS ?n) WHERE { ?s schema:educationalLevel ?o }",
    "skos:relatedMatch (fuzzy)": "SELECT (COUNT(*) AS ?n) WHERE { ?s skos:relatedMatch ?o }",
    "esco:Occupation": "SELECT (COUNT(?s) AS ?n) WHERE { ?s a esco:Occupation }",
    "esco:Skill": "SELECT (COUNT(?s) AS ?n) WHERE { ?s a esco:Skill }",
    "esco:relatedEssentialSkill": "SELECT (COUNT(*) AS ?n) WHERE { ?s esco:relatedEssentialSkill ?o }",
    "esco:relatedOptionalSkill": "SELECT (COUNT(*) AS ?n) WHERE { ?s esco:relatedOptionalSkill ?o }",
    "group skos:broadMatch category": "SELECT (COUNT(*) AS ?n) WHERE { ?g skos:broadMatch ?c . "
                                      "?c skos:inScheme <http://example.org/coursera/scheme/categories> }",
}


def counts_match(store: ox.Store) -> tuple[bool, str]:
    bad = []
    expected = expected_counts()
    for name, query in ACTUAL.items():
        got = scalar(store, query)
        if got != expected[name]:
            bad.append(f"{name}: got {got:,}, expected {expected[name]:,}")
    return not bad, f"{len(ACTUAL) - len(bad)}/{len(ACTUAL)} counts equal to the data" + \
        "".join(f"\n      {b}" for b in bad)


def join_links_exact(store: ox.Store) -> tuple[bool, str]:
    """J2 (RML join over all skills) must produce exactly the links the Python rules predict, no more, no less."""
    details, ok = [], True
    for link in ("closeMatch", "broadMatch"):
        expected = {(SKILL + r["skill_key"], r["uri"]) for r in read_csv("expected_links.csv") if r["link"] == link}
        got = {(q.subject.value, q.object.value)
               for q in store.quads_for_pattern(None, ox.NamedNode(SKOS + link), None)
               if q.subject.value.startswith(SKILL)}
        ok &= got == expected
        details.append(f"{link} {len(got & expected)}/{len(expected)} (extra {len(got - expected)})")
    return ok, ", ".join(details)


def one_pref_label_per_language(store: ox.Store) -> tuple[bool, str]:
    n = scalar(store, """SELECT (COUNT(*) AS ?n) WHERE { SELECT ?c ?l WHERE {
        ?c skos:prefLabel ?x . BIND (lang(?x) AS ?l) } GROUP BY ?c ?l HAVING (COUNT(?x) > 1) }""")
    return n == 0, f"{n} (concept, language) pairs with >1 prefLabel"


def pref_alt_disjoint(store: ox.Store) -> tuple[bool, str]:
    n = scalar(store, "SELECT (COUNT(*) AS ?n) WHERE { ?c skos:prefLabel ?x ; skos:altLabel ?x }")
    return n == 0, f"{n} labels both pref and alt"


def one_name_per_provider(store: ox.Store) -> tuple[bool, str]:
    n = scalar(store, """SELECT (COUNT(*) AS ?n) WHERE { SELECT ?p WHERE { ?p a schema:Organization ;
        schema:name ?x } GROUP BY ?p HAVING (COUNT(?x) > 1) }""")
    return n == 0, f"{n} providers with >1 name (slug collision)"


def no_dangling_links(store: ox.Store) -> tuple[bool, str]:
    n = scalar(store, """SELECT (COUNT(DISTINCT ?o) AS ?n) WHERE {
        { ?x schema:teaches ?o . FILTER NOT EXISTS { ?o a skos:Concept } } UNION
        { ?x skos:closeMatch|skos:broadMatch ?o .                    # Coursera skill -> ESCO skill (J2)
          ?x skos:inScheme <http://example.org/coursera/scheme/skills> .
          FILTER NOT EXISTS { ?o a esco:Skill } } UNION
        { ?x skos:broadMatch ?o .                                     # ESCO group -> category (crosswalk)
          ?x skos:inScheme <http://data.europa.eu/esco/concept-scheme/skills-hierarchy> .
          FILTER NOT EXISTS { ?o skos:inScheme <http://example.org/coursera/scheme/categories> } } UNION
        { ?x esco:relatedEssentialSkill|esco:relatedOptionalSkill ?o . FILTER NOT EXISTS { ?o a esco:Skill } } UNION
        { ?x skos:relatedMatch ?o . FILTER NOT EXISTS { ?o a skos:Concept } } }""")
    return n == 0, f"{n} link targets not defined in the graph"


def esco_skills_reach_a_category(store: ox.Store) -> tuple[bool, str]:
    total = scalar(store, "SELECT (COUNT(?s) AS ?n) WHERE { ?s a esco:Skill }")
    orphans = scalar(store, """SELECT (COUNT(?s) AS ?n) WHERE { ?s a esco:Skill .
        FILTER NOT EXISTS { ?s skos:broader+ ?g . ?g skos:broadMatch ?c .
                            ?c skos:inScheme <http://example.org/coursera/scheme/categories> } }""")
    return orphans == 0, f"{total - orphans}/{total} ESCO skills reach a Coursera category (crosswalk intact)"


CHECKS = (
    ("hand-written example is included in the graph", example_included),
    ("counts recomputed from the clean data", counts_match),
    ("RML join J2 = Python matching rules (exact sets)", join_links_exact),
    ("SKOS: at most one prefLabel per concept and language", one_pref_label_per_language),
    ("SKOS: prefLabel and altLabel disjoint", pref_alt_disjoint),
    ("one name per provider", one_name_per_provider),
    ("no dangling link targets", no_dangling_links),
    ("every ESCO skill reaches a Coursera category", esco_skills_reach_a_category),
)
