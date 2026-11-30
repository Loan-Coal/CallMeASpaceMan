"""Compact schema summary extracted FROM THE GRAPH (not hand-written), given to the LLM from stage S2 on.

Contents: prefixes; classes with instance counts; every predicate with its observed subject class ->
object class / datatype / language and one sample; the members of the small code lists (Coursera levels and
categories, SKOS schemes), which questions refer to by name.

Usage:  .venv/Scripts/python nl2sparql/schema.py      (rewrites nl2sparql/schema.txt)
"""

from __future__ import annotations

from config import HERE
from endpoint import query

SCHEMA_FILE = HERE / "schema.txt"

PREFIXES = {
    "schema": "https://schema.org/",
    "esco": "http://data.europa.eu/esco/model#",
    "skos": "http://www.w3.org/2004/02/skos/core#",
    "level": "http://example.org/coursera/level/",
    "category": "http://example.org/coursera/category/",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
}
DATA_CLASSES = "schema:Course schema:Organization schema:AggregateRating esco:Occupation esco:Skill skos:Concept"
CODE_LISTS = "<http://example.org/coursera/scheme/levels> <http://example.org/coursera/scheme/categories>"


def prefix_block() -> str:
    return "\n".join(f"PREFIX {p}: <{iri}>" for p, iri in PREFIXES.items())


def short(iri: str) -> str:
    for prefix, base in PREFIXES.items():
        if iri.startswith(base) and "/" not in iri[len(base):]:
            return f"{prefix}:{iri[len(base):]}"
    return f"<{iri}>"


def rows(sparql: str) -> tuple[tuple[str, ...], ...]:
    result = query(prefix_block() + "\n" + sparql)
    if not result.ok:
        raise RuntimeError(f"schema query failed: {result.error}")
    return result.rows


def classes() -> list[str]:
    lines = []
    for cls, n, comment in rows(f"""SELECT ?c (COUNT(?s) AS ?n) (SAMPLE(?k) AS ?comment) WHERE {{
            VALUES ?c {{ {DATA_CLASSES} }} ?s a ?c . OPTIONAL {{ ?c rdfs:comment ?k }} }}
            GROUP BY ?c ORDER BY DESC(?n)"""):
        lines.append(f"- {short(cls)} ({int(n):,} instances){': ' + comment if comment else ''}")
    return lines


def predicate_shapes(predicate: str) -> list[str]:
    shapes = rows(f"""SELECT ?sc ?oc ?dt ?lang (COUNT(*) AS ?n) WHERE {{
            ?s <{predicate}> ?o . OPTIONAL {{ ?s a ?sc }} OPTIONAL {{ ?o a ?oc }}
            BIND (IF(isLiteral(?o), str(datatype(?o)), "") AS ?dt) BIND (lang(?o) AS ?lang) }}
            GROUP BY ?sc ?oc ?dt ?lang ORDER BY DESC(?n) LIMIT 4""")
    out = []
    for sc, oc, dt, lang, _ in shapes:
        target = short(oc) if oc else (f'"text"@{lang}' if lang else short(dt) if dt else "IRI")
        out.append(f"{short(sc) if sc else '?'} -> {target}")
    return list(dict.fromkeys(out))


def predicates() -> list[str]:
    lines = []
    for predicate, n in rows("SELECT ?p (COUNT(*) AS ?n) WHERE { ?s ?p ?o . ?s a ?c . "
                             f"VALUES ?c {{ {DATA_CLASSES} }} FILTER (?p != rdf:type) }} GROUP BY ?p ORDER BY DESC(?n)"):
        sample = rows(f"SELECT ?o WHERE {{ ?s <{predicate}> ?o }} LIMIT 1")[0][0][:60]
        lines.append(f"- {short(predicate)} ({int(n):,}): {'; '.join(predicate_shapes(predicate))}  e.g. {sample}")
    return lines


def code_lists() -> list[str]:
    lines = []
    for scheme, members in rows(f"""SELECT ?scheme (GROUP_CONCAT(CONCAT(STR(?i), "|", STR(?l)); SEPARATOR="~") AS ?members)
            WHERE {{ VALUES ?scheme {{ {CODE_LISTS} }} ?i skos:inScheme ?scheme ; skos:prefLabel ?l }}
            GROUP BY ?scheme"""):
        items = sorted({tuple(m.split("|", 1)) for m in members.split("~")})
        lines.append(f"- skos:inScheme {short(scheme)}: " + ", ".join(f"{short(i)} \"{label}\"" for i, label in items))
    return lines


NOTES = """Notes:
- Courses (Schema.org) and ESCO (official IRIs, esco: ontology) meet through the Coursera skills:
  ?course schema:teaches ?courseraSkill . ?courseraSkill skos:closeMatch ?escoSkill  (same label)
  or skos:broadMatch ?escoSkill (the ESCO skill is broader). skos:relatedMatch = weak fuzzy link to an ESCO group.
- ESCO skills and groups form a hierarchy with skos:broader (several parents possible). Use skos:broader* / +.
  ESCO groups are skos:Concept in skos:inScheme <http://data.europa.eu/esco/concept-scheme/skills-hierarchy>.
- Coursera categories: ?course schema:about ?category. ESCO groups map to them with ?group skos:broadMatch ?category.
- Labels are language-tagged (en, fr, es, ar; Coursera also zh). Job and skill names: skos:prefLabel "name"@en.
  Course titles: schema:name, tagged with the course language (schema:inLanguage).
- Rating: ?course schema:aggregateRating/schema:ratingValue (xsd:decimal); unrated courses have none."""


def build() -> str:
    parts = ["Prefixes:", prefix_block(), "", "Classes:", *classes(), "", "Predicates (subject class -> object):",
             *predicates(), "", "Code lists (individuals):", *code_lists(), "", NOTES]
    return "\n".join(parts) + "\n"


def load() -> str:
    if not SCHEMA_FILE.exists():
        SCHEMA_FILE.write_text(build(), encoding="utf-8")
    return SCHEMA_FILE.read_text(encoding="utf-8")


if __name__ == "__main__":
    SCHEMA_FILE.write_text(build(), encoding="utf-8")
    print(SCHEMA_FILE.read_text(encoding="utf-8"))
