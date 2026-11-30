"""Run the whole pre-processing in order (raw archives -> data/clean/).

Usage:  .venv/Scripts/python preprocess/run_all.py
"""

from __future__ import annotations

import build_rml_inputs
import clean_coursera
import extract_esco

STEPS = (("ESCO extraction", extract_esco.main), ("Coursera cleaning", clean_coursera.main),
         ("RML inputs", build_rml_inputs.main))


def main() -> None:
    for title, step in STEPS:
        print(f"\n##### {title}")
        step()


if __name__ == "__main__":
    main()
