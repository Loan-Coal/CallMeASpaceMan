# CallMeASpaceMan — Which Coursera courses for the job I want?

Integrates **Coursera courses** (Kaggle dump, CSV) and **ESCO occupations and skills** (v1.2.1 JSON-LD, read as
plain JSON) into one RDF graph. ESCO keeps its official IRIs and ontology; Coursera is described with Schema.org
and its skills are linked to ESCO (`skos:closeMatch` / `broadMatch` by an RML join on the normalized label,
`relatedMatch` for weak fuzzy matches). Labels in en, fr, es, zh, ar.

## Layout
| Path | Content |
|---|---|
| `preprocess/` | Python pre-processing: cleaning, language detection, label index for the join, fuzzy group links |
| `model/target-example.ttl` | Hand-written target RDF (spec + test oracle of the mappings) |
| `mappings/*.rml.ttl` | RML mappings (legacy RML; CSV and JSONPath) |
| `output/graph.ttl` | Generated graph |
| `queries/cq*.rq` | The 4 competency questions (gold SPARQL); results in `queries/results/` |
| `scripts/build.py` | Build: RML → checks → gold queries → answers recomputed without RDF (`verify_results.py`) |
| `nl2sparql/` | Mission 3: NL → SPARQL with Ollama (qwen2.5:14b) on corese-server, 5 stages scored against the gold queries |
| `report/` | LaTeX report |
| `scripts/package.py` | Submission zip → `dist/` |
| `PROJECT.md` | Decisions, iteration log, open points |

## Run
Requirements: Java ≥ 21, Python ≥ 3.12. Jars in `tools/`: `rmlmapper.jar` (RMLMapper 8.1.0), `corese-server.jar`
(Corese 4.5.0, for Mission 3) and optionally `corese-command.jar` (Corese 4.6.2). Mission 3 also needs Ollama with `qwen2.5:14b`.

```bash
python -m venv .venv && .venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python scripts/build.py              # RML + checks + queries (uses data/clean/, committed); the RML join takes most of the time
.venv/Scripts/python scripts/build.py --preprocess # also redo pre-processing (needs data/raw/, see data/raw/README.md)
java -jar tools/corese-command.jar query -i output/graph.ttl -q queries/cq1_recommend.rq -r csv

.venv/Scripts/python nl2sparql/serve.py           # corese-server on :8080; keep it running
.venv/Scripts/python nl2sparql/evaluate.py        # 3 CQs x 5 stages x 3 seeds -> nl2sparql/results.csv, runs/*.json
.venv/Scripts/python scripts/package.py           # dist/CallMeASpaceMan.zip
```
