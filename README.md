# Coursera x ESCO: which courses prepare for which job?

Knowledge Engineering project (RML, Franck Michel). Two independent real-world sources lifted to one RDF graph:

| Source | Format | What we use |
|---|---|---|
| Coursera courses (Kaggle `elvinrustam/coursera-dataset`) | CSV | 6,093 courses, their provider, level, rating, categories and the skills they teach |
| ESCO v1.2.1 classification (European Commission) | JSON(-LD) | 3,039 occupations, 13,939 skills, 640 skill groups, essential/optional occupation-skill links |

Join: Coursera skill labels = ESCO skill labels after the same normalization (`preprocess/textnorm.py`),
done by an RML join (J2) that produces `skos:closeMatch` links.

## Layout

```
preprocess/   Python cleaning (CSV/JSON in, tidy CSV/JSON out)       -> data/clean/
model/        target-example.ttl: hand-written target RDF (the oracle), esco-model.rdf (ESCO ontology, reference)
mappings/     coursera.rml.ttl, esco.rml.ttl (RML), check_output.py (tests the RDF)
output/       coursera-esco.ttl: the RDF produced by RMLMapper (430,760 triples)
queries/      cq1..cq3 .rq: the 3 competency questions, verify_results.py (same answers without RDF)
results/      cq1..cq3 .csv/.md: query results from Corese
nl2sparql/    nl2sparql.py: NL -> SPARQL prototype (5 cumulative variants), examples/, runs/
report/       report-notes.md: the facts and numbers for the report
tools/        rmlmapper-8.1.0-r380-all.jar, corese-command-standalone.jar (not in git)
```

## Run

Windows: `./run_all.ps1` (about 12 minutes). Step by step:

```powershell
python preprocess/extract_esco.py ; python preprocess/clean_coursera.py ; python preprocess/match_skills.py
java -Xmx6g -jar tools/rmlmapper-8.1.0-r380-all.jar -m mappings/coursera.rml.ttl mappings/esco.rml.ttl -o output/coursera-esco.ttl -s turtle
python mappings/check_output.py
java -jar tools/corese-command-standalone.jar query -i output/coursera-esco.ttl -q queries/cq1-courses-for-a-job.rq -r markdown
python nl2sparql/nl2sparql.py --backend anthropic      # or --backend ollama --model qwen2.5-coder:7b, or --backend dry
```

Corese GUI (for the screenshots): File > Load > `output/coursera-esco.ttl`, then paste a `queries/*.rq` in the Query tab and Run.
