"""Compare a generated result with the gold result, ignoring variable names and row order.

- key precision / recall: the gold key column (e.g. course titles) against the generated column that
  overlaps it most (the model picks its own variable names).
- columns matched: gold columns whose value set equals the value set of some generated column.
IRIs in the generated result are replaced by their label first (the model often returns ?course, not its title).
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, replace

from endpoint import Result, query

LABEL_BATCH = 200
IRI = re.compile(r"^https?://[^\s<>\"{}|\^`]+$")


@dataclass(frozen=True)
class Score:
    parse_ok: bool
    rows: int
    precision: float
    recall: float
    columns_matched: int
    columns_gold: int


def norm(value: str) -> str:
    text = value.strip()
    try:
        return f"{float(text):g}"
    except ValueError:
        return text.casefold()


def column(result: Result, index: int) -> set[str]:
    return {norm(row[index]) for row in result.rows if index < len(row) and row[index]}


def labels_of(iris: set[str]) -> dict[str, str]:
    """English label (else any label) of each IRI, so an answer giving IRIs is compared with gold labels."""
    out: dict[str, str] = {}
    ordered = sorted(iris)
    for start in range(0, len(ordered), LABEL_BATCH):
        values = " ".join(f"<{iri}>" for iri in ordered[start:start + LABEL_BATCH])
        result = query(f"""SELECT ?e (COALESCE(SAMPLE(?en), SAMPLE(?any)) AS ?l) WHERE {{
            VALUES ?e {{ {values} }}
            OPTIONAL {{ ?e <http://www.w3.org/2004/02/skos/core#prefLabel>|<http://www.w3.org/2000/01/rdf-schema#label> ?any }}
            OPTIONAL {{ ?e <http://www.w3.org/2004/02/skos/core#prefLabel>|<http://www.w3.org/2000/01/rdf-schema#label> ?en
                        FILTER (lang(?en) = "en") }} }} GROUP BY ?e""")
        if not result.ok:
            print(f"  warning: label lookup failed: {result.error[:200]}", file=sys.stderr)
            continue
        out.update({e: label for e, label in result.rows if label})
    return out


def with_labels(result: Result) -> Result:
    iris = {v for row in result.rows for v in row if IRI.match(v)}
    if not iris:
        return result
    names = labels_of(iris)
    return replace(result, rows=tuple(tuple(names.get(v, v) for v in row) for row in result.rows))


def score(gold: Result, generated: Result, key: str) -> Score:
    golds = [column(gold, i) for i in range(len(gold.columns))]
    if not generated.ok:
        return Score(False, 0, 0.0, 0.0, 0, len(golds))
    generated = with_labels(generated)
    gens = [column(generated, i) for i in range(len(generated.columns))]
    key_gold = golds[gold.columns.index(key)]
    best = max(gens, key=lambda g: len(g & key_gold), default=set())
    hit = len(best & key_gold)
    return Score(True, len(generated.rows),
                 round(hit / len(best), 2) if best else 0.0,
                 round(hit / len(key_gold), 2) if key_gold else 0.0,
                 sum(1 for g in golds if g and g in gens), len(golds))
