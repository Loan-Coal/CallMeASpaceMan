"""Entity linking (stage S4): the LLM lists the named things in the question, a label lookup in the graph
turns each one into candidate IRIs. Exact (case-insensitive) label match first; substring match as fallback.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass

from endpoint import query
from llm import extract_json_list, generate
from schema import DATA_CLASSES, prefix_block, short

MAX_CANDIDATES = 5

MENTION_PROMPT = """List the specific named things mentioned in the question below: job titles, skill names,
course titles, providers, course categories, course levels. Copy them as written, singular form.
Answer with a JSON list of strings only, [] if there are none.
Example: "Which beginner courses teach Python to a future web developer?" -> ["beginner", "Python", "web developer"]

Question: {question}
"""


@dataclass(frozen=True)
class Candidate:
    mention: str
    iri: str
    cls: str
    label: str
    match: str   # "exact" | "contains"


def sparql_string(text: str) -> str:
    """Escape an LLM-produced mention before it goes into a SPARQL literal."""
    return " ".join(text.split()).replace("\\", "\\\\").replace('"', '\\"')


def lookup(mention: str) -> list[Candidate]:
    needle = sparql_string(mention.lower())
    if not needle:                      # an empty needle would "contain"-match everything
        return []
    for match, test in (("exact", f'lcase(str(?l)) = "{needle}"'), ("contains", f'contains(lcase(str(?l)), "{needle}")')):
        result = query(f"""{prefix_block()}
            SELECT DISTINCT ?e ?c ?l WHERE {{
              ?e skos:prefLabel|skos:altLabel|schema:name ?l . FILTER ({test})
              ?e a ?c . VALUES ?c {{ {DATA_CLASSES} }}
            }} LIMIT {MAX_CANDIDATES}""")
        if not result.ok:
            print(f"  warning: label lookup failed for {mention!r}: {result.error[:200]}", file=sys.stderr)
        elif result.rows:
            return [Candidate(mention, e, short(c), label, match) for e, c, label in result.rows]
    return []


def link(question: str, seed: int) -> tuple[list[str], list[Candidate]]:
    mentions = extract_json_list(generate(MENTION_PROMPT.format(question=question), seed))
    unique = {(c.mention, c.iri): c for m in mentions for c in lookup(m)}   # pref and alt label can both match
    return mentions, list(unique.values())


def describe(candidates: list[Candidate]) -> str:
    if not candidates:
        return "Entity linking found no named entity in the question."
    lines = [f'- "{c.mention}" -> <{c.iri}> a {c.cls}, label "{c.label}" ({c.match} match)' for c in candidates]
    return "Entities found in the graph (use these IRIs instead of matching labels):\n" + "\n".join(lines)
