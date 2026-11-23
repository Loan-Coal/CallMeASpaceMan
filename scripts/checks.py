"""Quality checks on the generated graph — the 'check' step of the data -> schema -> check -> iterate cycle.

Each check returns (passed, detail). Expected values come from the pre-processing outputs, so the RML
mappings are tested against what the Python side says they must produce.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pyoxigraph as ox

ROOT = Path(__file__).resolve().parent.parent
CLEAN = ROOT / "data" / "clean"
EXAMPLE = ROOT / "model" / "example.ttl"
ID = "https://w3id.org/callmeaspaceman/id/"
PREFIXES = """PREFIX cmas: <https://w3id.org/callmeaspaceman/def#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
PREFIX dct:  <http://purl.org/dc/terms/>
PREFIX source: <https://w3id.org/callmeaspaceman/id/source/>
"""


def scalar(store: ox.Store, query: str) -> int:
    row = next(iter(store.query(PREFIXES + query)))
    return int(row[0].value)


def read_csv(name: str) -> list[dict]:
    with (CLEAN / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def esco_mapped() -> dict:
    return json.loads((CLEAN / "esco_mapped.json").read_text(encoding="utf-8"))


def class_counts(store: ox.Store) -> dict[str, int]:
    q = "SELECT ?c (COUNT(?s) AS ?n) WHERE { ?s a ?c } GROUP BY ?c ORDER BY DESC(?n)"
    return {row["c"].value.rsplit("#", 1)[-1]: int(row["n"].value) for row in store.query(PREFIXES + q)}


def example_included(store: ox.Store) -> tuple[bool, str]:
    triples = list(ox.parse(path=str(EXAMPLE), format=ox.RdfFormat.TURTLE))
    missing = [t for t in triples if not any(store.quads_for_pattern(t.subject, t.predicate, t.object))]
    detail = f"{len(triples) - len(missing)}/{len(triples)} example triples found"
    return not missing, detail + "".join(f"\n      missing: {t}" for t in missing[:5])


def one_pref_label_per_language(store: ox.Store) -> tuple[bool, str]:
    n = scalar(store, """SELECT (COUNT(*) AS ?n) WHERE { SELECT ?c ?l WHERE {
        ?c skos:prefLabel ?x . BIND (lang(?x) AS ?l) } GROUP BY ?c ?l HAVING (COUNT(?x) > 1) }""")
    return n == 0, f"{n} (concept, language) pairs with >1 prefLabel"


def pref_alt_disjoint(store: ox.Store) -> tuple[bool, str]:
    n = scalar(store, "SELECT (COUNT(*) AS ?n) WHERE { ?c skos:prefLabel ?x ; skos:altLabel ?x }")
    return n == 0, f"{n} labels both pref and alt"


def skills_reach_an_area(store: ox.Store) -> tuple[bool, str]:
    total = scalar(store, "SELECT (COUNT(?s) AS ?n) WHERE { ?s a cmas:Skill }")
    orphans = scalar(store, """SELECT (COUNT(?s) AS ?n) WHERE { ?s a cmas:Skill .
        FILTER NOT EXISTS { ?s skos:broader+ ?a . ?a a cmas:SkillArea } }""")
    return orphans == 0, f"{total - orphans}/{total} skills reach an area via skos:broader+"


def no_dangling_skills(store: ox.Store) -> tuple[bool, str]:
    n = scalar(store, """SELECT (COUNT(DISTINCT ?s) AS ?n) WHERE {
        { ?x cmas:teaches ?s } UNION { ?x cmas:requiresSkill ?s } UNION
        { ?x cmas:requiresEssentialSkill ?s } UNION { ?x cmas:requiresOptionalSkill ?s }
        FILTER NOT EXISTS { ?s a cmas:Skill } }""")
    return n == 0, f"{n} skills used by courses/jobs but not defined"


def requirements_complete(store: ox.Store) -> tuple[bool, str]:
    data = esco_mapped()
    expected = len({(r["job"], r["skill"]) for r in data["essential"]}) + \
        len({(r["job"], r["skill"]) for r in data["optional"]})
    got = scalar(store, "SELECT (COUNT(*) AS ?n) WHERE { { ?j cmas:requiresEssentialSkill ?s } UNION "
                        "{ ?j cmas:requiresOptionalSkill ?s } }")
    return got == expected, f"{got:,} requirement triples, expected {expected:,}"


def join_links_complete(store: ox.Store) -> tuple[bool, str]:
    """The cross-source RML join (CSV child -> JSON parent) must produce every narrower link."""
    key_of = {s["id"]: s["key"] for s in esco_mapped()["skills"]}
    rows = read_csv("coursera_skill_broader.csv")
    found = sum(1 for r in rows if any(store.quads_for_pattern(
        ox.NamedNode(ID + "skill/" + r["skill_key"]),
        ox.NamedNode("http://www.w3.org/2004/02/skos/core#broader"),
        ox.NamedNode(ID + "skill/" + key_of[r["broader_id"]]))))
    return found == len(rows), f"{found}/{len(rows)} join-produced narrower links"


def merged_skills(store: ox.Store) -> tuple[bool, str]:
    expected = len({r["skill_key"] for r in read_csv("coursera_skill.csv")} & {s["key"] for s in esco_mapped()["skills"]})
    got = scalar(store, "SELECT (COUNT(?s) AS ?n) WHERE { ?s dct:source source:coursera , source:esco }")
    return got == expected, f"{got} skills carry both sources, expected {expected}"


CHECKS = (
    ("hand-written example is included in the graph", example_included),
    ("SKOS: at most one prefLabel per concept and language", one_pref_label_per_language),
    ("SKOS: prefLabel and altLabel disjoint", pref_alt_disjoint),
    ("every skill reaches an area (granularity chain intact)", skills_reach_an_area),
    ("no dangling skill references", no_dangling_skills),
    ("all ESCO requirements mapped", requirements_complete),
    ("cross-source RML join complete", join_links_complete),
    ("merged skills = pre-processing prediction", merged_skills),
)
