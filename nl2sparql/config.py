"""Settings shared by the NL -> SPARQL prototype."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "nl2sparql"
RUNS = HERE / "runs"

ENDPOINT = "http://localhost:8080/sparql"
QUERY_TIMEOUT_S = 180

OLLAMA = "http://localhost:11434/api/generate"
MODEL = "qwen2.5:14b"
LLM_OPTIONS = {"temperature": 0, "num_ctx": 16384}
# Ollama is not deterministic on this machine even at temperature 0 with a fixed seed (measured):
# every (stage, question) cell is run once per seed and reported as a spread.
SEEDS = (1, 2, 3)
LLM_TIMEOUT_S = 600

MAX_REPAIRS = 3


@dataclass(frozen=True)
class CompetencyQuestion:
    id: str
    question: str      # wording from the header of the gold query
    gold: Path         # gold SPARQL query
    key: str           # gold column scored with precision / recall


CQS = (
    CompetencyQuestion("cq1", "Which courses best prepare me to become a data analyst?",
                       ROOT / "queries" / "cq1_recommend.rq", "title"),
    CompetencyQuestion("cq2", "Which essential skills of a data analyst does no course teach, and which beginner "
                              "courses teach something in the same skill group instead?",
                       ROOT / "queries" / "cq2_same_group.rq", "gapSkill"),
    CompetencyQuestion("cq3", "In each Coursera category, how many skills do jobs require as essential, how many "
                              "skills do its courses teach, how many required skills are covered by at least one "
                              "course, and how many taught skills are linked to an ESCO skill?",
                       ROOT / "queries" / "cq3_area_coverage.rq", "category"),
)
