# CallMeASpaceMan — Which Coursera courses for the job I want?

Integrates **Coursera courses** (Kaggle dump, CSV) and **ESCO occupations and skills** (v1.2.1 JSON-LD, read as
plain JSON) into one RDF graph built on our own ontology and a multilingual SKOS skill thesaurus (en, fr, es, zh, ar).

## Layout
| Path | Content |
|---|---|
| `preprocess/` | Python pre-processing: cleaning, language detection, skill matching/merging, thesaurus keys |
| `ontology/cmas.ttl` | Our ontology (classes, properties, code lists) |
| `model/example.ttl` | Hand-written target RDF (spec + test oracle of the mappings) |
| `mappings/*.rml.ttl` | RML mappings (legacy RML; CSV and JSONPath) |
| `output/graph.ttl` | Generated graph (~565k triples with the ontology) |
| `queries/cq*.rq` | The 3 competency questions (gold SPARQL); results in `queries/results/` |
| `scripts/build.py` | Build: RML → checks → gold queries |
| `PROJECT.md` | Decisions, iteration log, open points |

## Run
Requirements: Java ≥ 21, Python ≥ 3.12. Jars in `tools/`: `rmlmapper.jar` (RMLMapper 8.1.0) and optionally
`corese-command.jar` (Corese 4.6.2 standalone).

```bash
python -m venv .venv && .venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python scripts/build.py              # RML + checks + queries (uses data/clean/, committed)
.venv/Scripts/python scripts/build.py --preprocess # also redo pre-processing (needs data/raw/, see data/raw/README.md)
java -jar tools/corese-command.jar query -i output/graph.ttl ontology/cmas.ttl -q queries/cq1_recommend.rq -r csv
```
