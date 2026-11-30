"""Summarize results.csv into the LaTeX table of the report (report/nl2sparql_results.tex).

Per stage and question: runs with at least one row, mean key recall, mean key precision (over the seeds).
Usage:  .venv/Scripts/python nl2sparql/report_table.py
"""

from __future__ import annotations

import csv
from statistics import mean

from config import CQS, HERE, ROOT

OUT = ROOT / "report" / "nl2sparql_results.tex"


def cell(rows: list[dict]) -> str:
    if not rows:
        return "--"
    answered = sum(1 for r in rows if int(r["rows"]) > 0)
    recall = mean(float(r["recall"]) for r in rows)
    precision = mean(float(r["precision"]) for r in rows)
    return f"{answered}/{len(rows)} & {recall:.2f} & {precision:.2f}"


def write(rows: list[dict]) -> None:
    stages = sorted({r["stage"] for r in rows})
    lines = [r"\begin{center}\small", r"\begin{tabular}{@{}l" + "rrr" * len(CQS) + "@{}}", r"\toprule",
             " & " + " & ".join(rf"\multicolumn{{3}}{{c}}{{{cq.id.upper()}}}" for cq in CQS) + r" \\",
             " & " + " & ".join(["rows & R & P"] * len(CQS)) + r" \\", r"\midrule"]
    for stage in stages:
        cells = [cell([r for r in rows if r["stage"] == stage and r["cq"] == cq.id]) for cq in CQS]
        lines.append(f"{stage} & " + " & ".join(cells) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{center}"]
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"-> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    write(list(csv.DictReader((HERE / "results.csv").open(encoding="utf-8"))))
