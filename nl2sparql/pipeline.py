"""One question through one stage: prompt -> LLM -> SPARQL -> endpoint (-> repair, S5 only)."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

import linking
import prompts
import schema
from config import MAX_REPAIRS
from endpoint import Result, query
from llm import extract_sparql, generate

VOCAB_TERM = re.compile(r"\b((?:schema|esco):\w+)")   # terms of the vocabularies the graph uses
USED_PREFIX = re.compile(r"(?<![\w<\"'#:.-])([A-Za-z][\w-]*):(?=[A-Za-z_])")   # "/" allowed: a/b paths
DECLARED_PREFIX = re.compile(r"PREFIX\s+([\w-]*):", re.IGNORECASE)
IRI_OR_STRING = re.compile(r"<[^>\s]*>|\"[^\"]*\"|'[^']*'")
COMMENT = re.compile(r"#[^\n]*")


def undeclared(sparql: str) -> set[str]:
    body = COMMENT.sub(" ", IRI_OR_STRING.sub(" ", sparql))   # prefixes in IRIs, literals, comments do not count
    return set(USED_PREFIX.findall(body)) - set(DECLARED_PREFIX.findall(sparql))


def complete_prefixes(sparql: str) -> str:
    """Round 2: declare the graph's known prefixes that the model used without declaring."""
    missing = sorted(undeclared(sparql) & set(schema.PREFIXES))
    lines = [f"PREFIX {p}: <{schema.PREFIXES[p]}>" for p in missing]
    return "\n".join([*lines, sparql]) if lines else sparql


@dataclass(frozen=True)
class Attempt:
    prompt: str
    answer: str
    sparql: str
    ok: bool
    rows: int
    error: str
    seconds: float


def problem_of(sparql: str, result: Result, known_terms: set[str]) -> str:
    """What the repair loop tells the model. Empty string = nothing to repair."""
    if not result.ok:
        return f"the endpoint rejected the query: {result.error[:600]}"
    unknown_prefixes = sorted(undeclared(sparql))
    if unknown_prefixes:
        return f"undefined prefixes (the endpoint ignores them silently): {', '.join(unknown_prefixes)}"
    unknown = sorted(set(VOCAB_TERM.findall(sparql)) - known_terms)
    if unknown:
        return f"these terms do not exist in the graph: {', '.join(unknown)}"
    if not result.rows:
        return "the query returned no rows; check the IRIs, labels, language tags and property paths against the schema"
    return ""


def run(stage: prompts.Stage, question: str, seed: int) -> dict:
    schema_text = schema.load() if stage.schema else ""
    mentions, candidates = linking.link(question, seed) if stage.linking else ([], [])
    base = prompts.build(stage, question, schema_text, linking.describe(candidates))
    prompt = base
    known_terms = set(VOCAB_TERM.findall(schema_text))
    attempts: list[Attempt] = []
    for _ in range(1 + (MAX_REPAIRS if stage.repair else 0)):
        answer = generate(prompt, seed)
        sparql = complete_prefixes(extract_sparql(answer))
        result = query(sparql)
        problem = problem_of(sparql, result, known_terms)
        attempts.append(Attempt(prompt, answer, sparql, result.ok, len(result.rows), result.error[:600], result.seconds))
        if not problem or not stage.repair:
            break
        prompt = prompts.repair(base, sparql, problem)   # only the last attempt is shown
    return {"stage": stage.name, "seed": seed, "question": question, "mentions": mentions,
            "candidates": [asdict(c) for c in candidates], "attempts": [asdict(a) for a in attempts],
            "final": result}
