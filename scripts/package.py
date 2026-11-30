"""Build the submission zip: mappings, RDF files, code, queries, report.

Usage:  .venv/Scripts/python scripts/package.py      -> dist/CallMeASpaceMan.zip
Not included: data/clean (inputs, re-built by preprocess/), query result CSVs, tools/ (third-party jars).
"""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "dist" / "CallMeASpaceMan.zip"
FILES = ("README.md", "requirements.txt", "ontology/cmas.ttl", "model/example.ttl", "output/graph.ttl",
         "report/report.pdf", "preprocess/area_crosswalk.csv", "nl2sparql/examples.md", "nl2sparql/schema.txt",
         "nl2sparql/results.csv")
GLOBS = ("mappings/*.rml.ttl", "preprocess/*.py", "scripts/*.py", "nl2sparql/*.py", "nl2sparql/runs/*.json",
         "nl2sparql/runs/round*/results.csv", "queries/*.rq")


def collect() -> list[Path]:
    paths = [ROOT / f for f in FILES] + [p for g in GLOBS for p in sorted(ROOT.glob(g))]
    missing = [p for p in paths if not p.is_file()]
    if missing:
        sys.exit("missing: " + ", ".join(str(p.relative_to(ROOT)) for p in missing))
    return paths


def main() -> None:
    paths = collect()
    OUT.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in paths:
            archive.write(path, f"CallMeASpaceMan/{path.relative_to(ROOT).as_posix()}")
            print(f"  {path.relative_to(ROOT).as_posix()}")
    print(f"{len(paths)} files -> {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
