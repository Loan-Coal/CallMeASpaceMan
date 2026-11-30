"""Compact schema summary extracted FROM THE GRAPH (not hand-written), given to the LLM from stage S2 on.

Contents: prefixes; classes with instance counts and ontology comments; every predicate with its
observed subject class -> object class / datatype / language and one sample; the instances of small
code lists (levels, kinds, sources, areas), which questions refer to by name.

Usage:  .venv/Scripts/python nl2sparql/schema.py      (rewrites nl2sparql/schema.txt)
"""

from __future__ import annotations

from config import HERE
from endpoint import query

SCHEMA_FILE = HERE / "schema.txt"
CODE_LIST_MAX = 12

PREFIXES = {
    "cmas": "https://w3id.org/callmeaspaceman/def#",
    "level": "https://w3id.org/callmeaspaceman/id/level/",
    "kind": "https://w3id.org/callmeaspaceman/id/kind/",
    "source": "https://w3id.org/callmeaspaceman/id/source/",
    "area": "https://w3id.org/callmeaspaceman/id/area/",
    "skos": "http://www.w3.org/2004/02/skos/core#",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "dct": "http://purl.org/dc/terms/",
    "schema": "http://schema.org/",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
    "owl": "http://www.w3.org/2002/07/owl#",
}
DATA_CLASSES = "cmas:Course cmas:Provider cmas:Job cmas:Skill cmas:SkillGroup cmas:SkillArea cmas:Level " \
               "cmas:CourseKind cmas:Source"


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
    for cls, members in rows(f"""SELECT ?c (GROUP_CONCAT(CONCAT(STR(?i), "|", STR(?l)); SEPARATOR="~") AS ?members)
            WHERE {{ {{ SELECT ?c WHERE {{ VALUES ?c {{ {DATA_CLASSES} }} ?x a ?c }} GROUP BY ?c
                       HAVING (COUNT(?x) <= {CODE_LIST_MAX}) }}
                    ?i a ?c . OPTIONAL {{ ?i skos:prefLabel|rdfs:label ?l }} }} GROUP BY ?c"""):
        items = sorted({tuple(m.split("|", 1)) for m in members.split("~")})
        lines.append(f"- {short(cls)}: " + ", ".join(f"{short(i)} \"{label}\"" for i, label in items))
    return lines


NOTES = """Notes:
- Skills, skill groups and areas form one SKOS hierarchy with skos:broader:
  skill -> (narrower skill ->) skill -> skill group -> ... -> skill area. Use skos:broader+ / skos:broader*.
- Labels are language-tagged (en, fr, es, ar, zh). Job and skill names: skos:prefLabel "name"@en. Course titles: rdfs:label.
- A skill known to both sources has dct:source source:coursera AND dct:source source:esco."""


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
