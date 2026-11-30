"""Prompt builders. Each stage adds one ingredient to the previous one:

S1 zero-shot | S2 + schema | S3 + few-shot examples | S4 + entity linking | S5 + execute-and-repair loop
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from config import HERE

TASK = """Translate the question into one SPARQL 1.1 SELECT query over an RDF knowledge graph that integrates
Coursera courses with ESCO jobs and skills. Answer with the query only, in a ```sparql code block."""


@dataclass(frozen=True)
class Stage:
    name: str
    schema: bool
    examples: bool
    linking: bool
    repair: bool


STAGES = (
    Stage("S1", False, False, False, False),
    Stage("S2", True, False, False, False),
    Stage("S3", True, True, False, False),
    Stage("S4", True, True, True, False),
    Stage("S5", True, True, True, True),
)


def load_examples() -> list[tuple[str, str]]:
    text = (HERE / "examples.md").read_text(encoding="utf-8")
    examples = re.findall(r"### Q: (.+?)\n```sparql\n(.*?)```", text, re.DOTALL)
    if not examples:
        raise ValueError("no example found in examples.md (expected '### Q:' followed by a sparql block)")
    return examples


def build(stage: Stage, question: str, schema: str = "", entities: str = "") -> str:
    parts = [TASK]
    if stage.schema:
        parts.append("Graph schema (extracted from the data). Declare the prefixes you use.\n\n" + schema)
    if stage.examples:
        shots = "\n\n".join(f"Question: {q}\n```sparql\n{s.strip()}\n```" for q, s in load_examples())
        parts.append("Examples:\n\n" + shots)
    if stage.linking:
        parts.append(entities)
    parts.append(f"Question: {question}")
    return "\n\n".join(parts) + "\n"


def repair(previous_prompt: str, sparql: str, problem: str) -> str:
    return (f"{previous_prompt}\nYour previous query:\n```sparql\n{sparql}\n```\n"
            f"Problem: {problem}\nFix the query. Answer with the corrected query only, in a ```sparql code block.\n")
