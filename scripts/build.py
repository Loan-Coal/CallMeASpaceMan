"""Build the CMAS graph end to end, check it, and run the gold competency queries.

Usage:  .venv/Scripts/python scripts/build.py [--preprocess]

1. (optional) pre-processing: raw archives -> data/clean/            (preprocess/run_all.py)
2. RML: java -jar tools/rmlmapper.jar, both mappings in ONE run -> output/graph.ttl
   (one run, because coursera.rml.ttl joins with a triples map defined in esco.rml.ttl)
3. checks (scripts/checks.py) on graph + ontology, PASS/FAIL each
4. gold queries queries/cq*.rq -> queries/results/cq*.csv
Exit code 1 if any check fails or a query returns no rows.
"""

from __future__ import annotations

import argparse
import csv
import subprocess
import sys
import time
from pathlib import Path

import pyoxigraph as ox

from checks import CHECKS, class_counts

ROOT = Path(__file__).resolve().parent.parent
GRAPH = ROOT / "output" / "graph.ttl"
ONTOLOGY = ROOT / "ontology" / "cmas.ttl"
MAPPINGS = ("mappings/coursera.rml.ttl", "mappings/esco.rml.ttl")
RESULTS = ROOT / "queries" / "results"
JAVA_HEAP = "-Xmx8g"


def run_preprocessing() -> None:
    subprocess.run([sys.executable, str(ROOT / "preprocess" / "run_all.py")], cwd=ROOT, check=True)


def run_rml() -> float:
    GRAPH.parent.mkdir(exist_ok=True)
    cmd = ["java", JAVA_HEAP, "-jar", "tools/rmlmapper.jar"]
    for mapping in MAPPINGS:
        cmd += ["-m", mapping]
    cmd += ["-s", "turtle", "-o", str(GRAPH.relative_to(ROOT))]
    start = time.time()
    result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"RMLMapper failed:\n{result.stderr[-2000:]}")
    return time.time() - start


def load_store() -> ox.Store:
    store = ox.Store()
    for path in (GRAPH, ONTOLOGY):
        store.bulk_load(path=str(path), format=ox.RdfFormat.TURTLE)
    return store


def run_checks(store: ox.Store) -> bool:
    print("\n=== checks")
    all_ok = True
    for title, check in CHECKS:
        ok, detail = check(store)
        all_ok &= ok
        print(f"  [{'PASS' if ok else 'FAIL'}] {title}: {detail}")
    return all_ok


def term_text(term) -> str:
    return "" if term is None else term.value


def run_queries(store: ox.Store) -> bool:
    print("\n=== gold competency queries")
    RESULTS.mkdir(parents=True, exist_ok=True)
    all_ok = True
    for query_file in sorted((ROOT / "queries").glob("cq*.rq")):
        start = time.time()
        solutions = store.query(query_file.read_text(encoding="utf-8"))
        names = [v.value for v in solutions.variables]
        rows = [[term_text(row[name]) for name in names] for row in solutions]
        out = RESULTS / f"{query_file.stem}.csv"
        with out.open("w", encoding="utf-8", newline="") as handle:
            csv.writer(handle).writerows([names, *rows])
        all_ok &= bool(rows)
        print(f"  {query_file.name}: {len(rows)} rows in {time.time() - start:.1f} s -> {out.relative_to(ROOT)}")
    return all_ok


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--preprocess", action="store_true", help="re-run pre-processing first")
    args = parser.parse_args()
    if args.preprocess:
        run_preprocessing()
    seconds = run_rml()
    print(f"RMLMapper: {seconds:.1f} s -> {GRAPH.relative_to(ROOT)} ({GRAPH.stat().st_size / 1e6:.1f} MB)")
    store = load_store()
    print(f"triples (graph + ontology): {len(store):,}")
    print("instances per class:", class_counts(store))
    checks_ok = run_checks(store)
    queries_ok = run_queries(store)
    print("\nBUILD", "OK" if checks_ok and queries_ok else "FAILED")
    sys.exit(0 if checks_ok and queries_ok else 1)


if __name__ == "__main__":
    main()
