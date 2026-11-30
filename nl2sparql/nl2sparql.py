"""Mission 3 - NL -> SPARQL prototype over the Coursera x ESCO graph.

The method is built in 5 cumulative variants, so the report can show what each ingredient adds:
  v0  zero-shot        : the question + "write SPARQL" (the LLM knows nothing about our graph)
  v1  + schema         : a schema summary EXTRACTED FROM THE GRAPH (classes, properties, IRI patterns)
  v2  + entity linking : labels found in the question are looked up in the graph (exact IRI or label)
  v3  + few-shot       : 3 question/SPARQL pairs on OTHER questions (never the 3 CQs: no leakage)
  v4  + self-repair    : the query is executed; on a syntax error or an empty result, the error is sent
                         back to the LLM, which gets 2 more tries
Every generated query is executed with Corese and compared to the gold result (queries/cq*.rq).

Usage (from the project root):
  python nl2sparql/nl2sparql.py --backend anthropic            # needs ANTHROPIC_API_KEY (env or .env)
  python nl2sparql/nl2sparql.py --backend ollama --model qwen2.5-coder:7b
  python nl2sparql/nl2sparql.py --backend dry                  # only writes the prompts (no LLM)
  python nl2sparql/nl2sparql.py --variants v3 v4 --questions cq1
Outputs: nl2sparql/runs/<backend>/<variant>/<question>.{prompt.txt,rq,csv,log} and summary.csv
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import subprocess
import urllib.request
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "nl2sparql"
GRAPH = ROOT / "output" / "coursera-esco.ttl"
CORESE_JAR = ROOT / "tools" / "corese-command-standalone.jar"
VARIANTS = ["v0", "v1", "v2", "v3", "v4"]
MAX_REPAIRS = 2

QUESTIONS = {
    "cq1": "Which Coursera courses best prepare for the job \"data analyst\"? Rank the courses by how many of "
           "the job's essential skills they teach, give the top 10 with their provider, level and rating.",
    "cq2": "For which jobs do beginner-level Coursera courses rated at least 4.5 teach the most essential skills? "
           "Give the top 10 jobs with the number of essential skills covered, their total number of essential "
           "skills, the percentage covered and the number of courses.",
    "cq3": "Which areas of the ESCO skills hierarchy does Coursera cover best? For each second-level group of "
           "the hierarchy, count the Coursera courses that teach at least one skill below it; give the top 15.",
}
GOLD = {"cq1": "cq1-courses-for-a-job.rq", "cq2": "cq2-jobs-for-beginners.rq", "cq3": "cq3-skill-areas.rq"}


# --------------------------------------------------------------------------- SPARQL execution (Corese)
def run_sparql(query: str) -> tuple[list[dict] | None, str]:
    """Execute with corese-command. Returns (rows, error_message)."""
    qfile = HERE / ".tmp_query.rq"
    qfile.write_text(query, encoding="utf-8")
    proc = subprocess.run(["java", "-Xmx4g", "-jar", str(CORESE_JAR), "query", "-i", str(GRAPH),
                           "-q", str(qfile), "-r", "csv"], capture_output=True, text=True, timeout=600)
    qfile.unlink(missing_ok=True)
    out = "\n".join(l for l in proc.stdout.splitlines() if not l.startswith("Picked up"))
    err = "\n".join(l for l in proc.stderr.splitlines() if not l.startswith("Picked up"))
    if proc.returncode != 0 or ("Error" in err and not out.strip()):
        return None, (err or out).strip()[:1500]
    return list(csv.DictReader(io.StringIO(out))), ""


# --------------------------------------------------------------------------- v1: schema summary from the graph
SCHEMA_QUERY = """
SELECT ?class ?p (COUNT(*) AS ?n) (SAMPLE(?o) AS ?example) WHERE {
  ?s a ?class ; ?p ?o . FILTER(?p != <http://www.w3.org/1999/02/22-rdf-syntax-ns#type>)
} GROUP BY ?class ?p ORDER BY ?class DESC(?n)
"""


@lru_cache(maxsize=1)
def schema_summary() -> str:
    cache = HERE / "schema_summary.txt"
    if cache.exists():
        return cache.read_text(encoding="utf-8")
    rows, err = run_sparql(SCHEMA_QUERY)
    if rows is None:
        raise RuntimeError(err)
    lines = ["Prefixes: schema=<https://schema.org/> skos=<http://www.w3.org/2004/02/skos/core#> "
             "esco=<http://data.europa.eu/esco/model#> xsd=<http://www.w3.org/2001/XMLSchema#>",
             "IRI patterns: courses http://example.org/coursera/course/{kind}/{name}; levels "
             "http://example.org/coursera/level/{beginner|intermediate|advanced}; ESCO resources keep "
             "official IRIs http://data.europa.eu/esco/...",
             "Class -> property (number of triples) e.g. example value:"]
    current = None
    for r in rows:
        if r["class"] != current:
            current = r["class"]
            lines.append(f"\n{current}")
        ex = r["example"][:80]
        lines.append(f"  {r['p']} ({r['n']}) e.g. {ex}")
    lines.append("\nHand-written notes on the model (the 4 lines below are not extracted):\n  course schema:teaches ?courseraSkill . ?courseraSkill skos:closeMatch ?escoSkill "
                 "(same label as an ESCO skill) or skos:broadMatch ?escoGroup (fuzzy match on an ESCO skill group).\n"
                 "  ?occupation esco:relatedEssentialSkill|esco:relatedOptionalSkill ?escoSkill .\n"
                 "  ESCO skills and groups form a hierarchy with skos:broader (several parents possible); the 4 roots "
                 "have no skos:broader and are in skos:inScheme <http://data.europa.eu/esco/concept-scheme/skills-hierarchy>.\n"
                 "  ESCO labels are tagged @en; Coursera names and labels have no language tag.\n"
                 "  course schema:aggregateRating/schema:ratingValue (xsd:decimal); unrated courses have no rating.")
    text = "\n".join(lines)
    cache.write_text(text, encoding="utf-8")
    return text


# --------------------------------------------------------------------------- v2: entity linking on labels
LABEL_QUERY = """
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
PREFIX schema: <https://schema.org/>
SELECT ?s ?type ?label WHERE {
  { ?s a ?type ; skos:prefLabel|skos:altLabel ?label . VALUES ?type { <http://data.europa.eu/esco/model#Occupation> } }
  UNION { ?s skos:inScheme ?type ; skos:prefLabel ?label .
          VALUES ?type { <http://example.org/coursera/scheme/levels> <http://example.org/coursera/scheme/categories> } }
  UNION { ?s a schema:Organization ; schema:name ?label . BIND(schema:Organization AS ?type) }
}
"""


@lru_cache(maxsize=1)
def label_index() -> dict[str, list[tuple[str, str, str]]]:
    cache = HERE / "label_index.json"
    if not cache.exists():
        rows, err = run_sparql(LABEL_QUERY)
        if rows is None:
            raise RuntimeError(err)
        cache.write_text(json.dumps(rows), encoding="utf-8")
    index: dict[str, list] = {}
    for r in json.loads(cache.read_text(encoding="utf-8")):
        key = " ".join(re.findall(r"[\w\.']+", r["label"].lower()))    # same tokenization as the question
        index.setdefault(key, []).append((r["s"], r["type"], r["label"]))
    return index


def link_entities(question: str) -> str:
    """Longest-first n-gram lookup (1..6 words) of the question against graph labels."""
    words = re.findall(r"[\w\.']+", question.lower())       # "beginner-level" -> "beginner", "level"
    index, found, used = label_index(), [], set()
    for n in range(6, 0, -1):
        for i in range(len(words) - n + 1):
            if any(j in used for j in range(i, i + n)):
                continue
            gram = " ".join(words[i:i + n])
            if gram in index and len(gram) > 3:
                used.update(range(i, i + n))
                for iri, typ, label in index[gram][:3]:
                    found.append(f'"{gram}" -> <{iri}> (type <{typ}>, label "{label}")')
    return "\n".join(found) or "(no entity found)"


# --------------------------------------------------------------------------- prompt building
def few_shot() -> str:
    parts = []
    for f in sorted((HERE / "examples").glob("ex*.rq")):
        text = f.read_text(encoding="utf-8")
        question = text.splitlines()[0].lstrip("# ").strip()
        parts.append(f"Question: {question}\nSPARQL:\n{text}")
    return "\n\n".join(parts)


def build_prompt(variant: str, question: str) -> str:
    level = VARIANTS.index(variant)
    sections = ["You translate questions into SPARQL 1.1 SELECT queries over an RDF graph that integrates "
                "Coursera courses with the ESCO classification of occupations and skills. "
                "Answer with ONE SPARQL query in a ```sparql code block, nothing else."]
    if level >= 1:
        sections.append("GRAPH SCHEMA (extracted from the data):\n" + schema_summary())
    if level >= 2:
        sections.append("ENTITIES FOUND IN THE QUESTION (use these exact IRIs or labels):\n" + link_entities(question))
    if level >= 3:
        sections.append("EXAMPLES:\n" + few_shot())
    sections.append(f"QUESTION: {question}")
    return "\n\n".join(sections)


# --------------------------------------------------------------------------- LLM backends
def load_env() -> None:
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())


def call_llm(backend: str, model: str, messages: list[dict]) -> str:
    if backend == "anthropic":
        body = {"model": model, "max_tokens": 1500, "temperature": 0, "messages": messages}
        req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(),
                                     headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"],
                                              "anthropic-version": "2023-06-01", "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=180) as resp:
            return json.load(resp)["content"][0]["text"]
    if backend == "ollama":
        body = {"model": model, "stream": False, "options": {"temperature": 0}, "messages": messages}
        req = urllib.request.Request("http://localhost:11434/api/chat", data=json.dumps(body).encode(),
                                     headers={"content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as resp:
            return json.load(resp)["message"]["content"]
    raise ValueError(backend)


def extract_query(answer: str) -> str:
    match = re.search(r"```(?:sparql)?\s*(.*?)```", answer, re.S | re.I)
    return (match.group(1) if match else answer).strip()


# --------------------------------------------------------------------------- evaluation against gold
def norm_value(v: str) -> str:
    v = v.strip().lower()
    try:
        return f"{float(v):g}"
    except ValueError:
        return v


def score(gold: list[dict], pred: list[dict] | None) -> dict:
    """Answer F1 on the main answer column of the gold (first column), matched against the best predicted column,
    plus 'rows_ok': share of gold rows whose values ALL appear in one predicted row (numbers included)."""
    if pred is None:
        return {"executes": 0, "non_empty": 0, "answer_f1": 0.0, "rows_ok": 0.0}
    if not pred:
        return {"executes": 1, "non_empty": 0, "answer_f1": 0.0, "rows_ok": 0.0}
    key = list(gold[0])[0]
    gold_set = {norm_value(r[key]) for r in gold}
    best = 0.0
    for col in pred[0]:
        pred_set = {norm_value(r[col]) for r in pred}
        tp = len(gold_set & pred_set)
        if tp:
            p, r = tp / len(pred_set), tp / len(gold_set)
            best = max(best, 2 * p * r / (p + r))
    pred_rows = [{norm_value(v) for v in r.values()} for r in pred]
    ok = sum(any({norm_value(v) for v in g.values()} <= pr for pr in pred_rows) for g in gold)
    return {"executes": 1, "non_empty": 1, "answer_f1": round(best, 2), "rows_ok": round(ok / len(gold), 2)}


# --------------------------------------------------------------------------- main loop
def solve(backend: str, model: str, variant: str, qid: str, outdir: Path) -> dict:
    prompt = build_prompt(variant, QUESTIONS[qid])
    (outdir / f"{qid}.prompt.txt").write_text(prompt, encoding="utf-8")
    if backend == "dry":
        return {"question": qid, "variant": variant, "prompt_chars": len(prompt)}
    messages, log, tries = [{"role": "user", "content": prompt}], [], 0
    while True:
        answer = call_llm(backend, model, messages)
        query = extract_query(answer)
        rows, err = run_sparql(query)
        log.append(f"--- try {tries + 1}\n{query}\n>>> {'ERROR: ' + err if rows is None else f'{len(rows)} rows'}")
        problem = err if rows is None else ("The query returned no result." if not rows else "")
        if variant != "v4" or not problem or tries >= MAX_REPAIRS:
            break
        tries += 1
        messages += [{"role": "assistant", "content": answer},
                     {"role": "user", "content": f"Executing your query gave this problem:\n{problem}\n"
                                                 "Fix the query. Answer with ONE SPARQL query in a ```sparql block."}]
    (outdir / f"{qid}.rq").write_text(query, encoding="utf-8")
    (outdir / f"{qid}.log").write_text("\n".join(log), encoding="utf-8")
    if rows:
        with open(outdir / f"{qid}.csv", "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    gold, _ = run_sparql((ROOT / "queries" / GOLD[qid]).read_text(encoding="utf-8"))
    return {"question": qid, "variant": variant, "repairs": tries, "prompt_chars": len(prompt), **score(gold, rows)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend", choices=["anthropic", "ollama", "dry"], default="anthropic")
    parser.add_argument("--model", default="claude-sonnet-5-5")
    parser.add_argument("--variants", nargs="+", default=VARIANTS)
    parser.add_argument("--questions", nargs="+", default=list(QUESTIONS))
    args = parser.parse_args()
    load_env()
    results = []
    for variant in args.variants:
        outdir = HERE / "runs" / args.backend / variant
        outdir.mkdir(parents=True, exist_ok=True)
        for qid in args.questions:
            res = solve(args.backend, args.model, variant, qid, outdir)
            print(res, flush=True)
            results.append(res)
    summary = HERE / "runs" / args.backend / "summary.csv"
    with open(summary, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(results[-1]))
        writer.writeheader()
        writer.writerows(results)
    print("wrote", summary.relative_to(ROOT))


if __name__ == "__main__":
    main()
