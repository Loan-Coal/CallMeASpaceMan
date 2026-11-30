"""Run the 3 competency questions through stages S1-S5, once per seed, and score them against the gold queries.

Needs corese-server (nl2sparql/serve.py) and Ollama running.
Usage:  .venv/Scripts/python nl2sparql/evaluate.py [--stages S1 S5] [--cqs cq1] [--seeds 1] [--check-examples]
Writes nl2sparql/runs/<stage>_<cq>_s<seed>.json (prompts, answers, SPARQL, score), nl2sparql/results.csv
(one row per run) and report/nl2sparql_results.tex (summary per stage and question).
Earlier rounds are archived in nl2sparql/runs/round1, round2 (see PROJECT.md).
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from dataclasses import asdict

import pipeline
import prompts
import report_table
from config import CQS, HERE, RUNS, SEEDS
from endpoint import query
from schema import prefix_block
from score import score

FIELDS = ("stage", "cq", "seed", "parse_ok", "rows", "precision", "recall", "columns_matched", "columns_gold",
          "attempts", "seconds")
RESULTS = HERE / "results.csv"


def check_examples() -> bool:
    ok = True
    for question, sparql in prompts.load_examples():
        result = query(prefix_block() + "\n" + sparql)
        ok &= result.ok and bool(result.rows)
        print(f"  {'OK ' if result.ok and result.rows else 'BAD'} {len(result.rows):>4} rows  {question}")
    return ok


def evaluate(stage: prompts.Stage, cq, gold, seed: int) -> dict:
    start = time.time()
    run = pipeline.run(stage, cq.question, seed)
    final = run.pop("final")
    result = score(gold, final, cq.key)
    row = {"stage": stage.name, "cq": cq.id, "seed": seed, **asdict(result), "attempts": len(run["attempts"]),
           "seconds": round(time.time() - start)}
    (RUNS / f"{stage.name}_{cq.id}_s{seed}.json").write_text(
        json.dumps({**run, "score": row}, ensure_ascii=False, indent=2), encoding="utf-8")
    return row


def merge_results(rows: list[dict]) -> list[dict]:
    """Keep rows from earlier runs for the (stage, cq, seed) cells not re-run."""
    old = list(csv.DictReader(RESULTS.open(encoding="utf-8"))) if RESULTS.exists() else []
    done = {(r["stage"], r["cq"], str(r["seed"])) for r in rows}
    merged = sorted([r for r in old if (r["stage"], r["cq"], r["seed"]) not in done] + rows,
                    key=lambda r: (r["stage"], r["cq"], int(r["seed"])))
    with RESULTS.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(merged)
    return merged


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stages", nargs="*", default=[s.name for s in prompts.STAGES])
    parser.add_argument("--cqs", nargs="*", default=[c.id for c in CQS])
    parser.add_argument("--seeds", nargs="*", type=int, default=list(SEEDS))
    parser.add_argument("--check-examples", action="store_true")
    args = parser.parse_args()
    if args.check_examples:
        sys.exit(0 if check_examples() else 1)
    RUNS.mkdir(exist_ok=True)
    golds = {cq.id: query(cq.gold.read_text(encoding="utf-8")) for cq in CQS if cq.id in args.cqs}
    for cq_id, gold in golds.items():
        if not gold.ok or not gold.rows:
            sys.exit(f"gold query {cq_id} failed on the endpoint: {gold.error}")
    for stage in (s for s in prompts.STAGES if s.name in args.stages):
        for cq in (c for c in CQS if c.id in args.cqs):
            for seed in args.seeds:
                try:
                    row = evaluate(stage, cq, golds[cq.id], seed)
                except RuntimeError as err:          # LLM down: log the cell, keep going
                    print(f"FAILED {stage.name} {cq.id} seed={seed}: {err}", file=sys.stderr, flush=True)
                    continue
                merge_results([row])                 # saved after every cell: a crash loses nothing
                print("  ".join(f"{k}={row[k]}" for k in FIELDS), flush=True)
    report_table.write(merge_results([]))


if __name__ == "__main__":
    main()
