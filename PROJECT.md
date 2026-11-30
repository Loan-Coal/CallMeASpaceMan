# Data Integration Project — Working Notes

Course: "Lifting Data to RDF" — Franck Michel (Université Côte d'Azur / CNRS / Inria / I3S).
Solo project. **Priority: learning the concepts, not just shipping the deliverables.**

This file is the shared understanding between me and Claude. It tracks:
1. what the project asks for,
2. the decisions I have to make (each one brainstormed together, then recorded),
3. the concepts I need to understand along the way (there is a hand-written test).

Status legend: `OPEN` (not discussed) · `DISCUSSING` · `DECIDED` (with rationale)

---

## 1. What the project asks for

### Mission 1: choose the data
- Find a use case that integrates **2 data sources** (to study correlations, make recommendations, ...). Any topic.
- The sources must **exist**, be **independent**, contain **real-world data**, and be reachable as a local dump or over HTTP (Web API).
- Formats: CSV / JSON / XML.
- Pre-process if needed: remove outliers and missing values, and harmonize syntactic variations (location names, units, languages).

### Mission 2: lift the data to RDF and query it
- Translate both sources to RDF with **RML** and run them with **RMLMapper**.
  - Choose target vocabularies (Schema.org, DBpedia, LOV, ...).
  - Define a resource naming (IRI) strategy.
  - Write an **example of the RDF to generate**, by hand, before writing the mapping.
  - Define **how to join** the 2 sources (identifier? name? coordinates?).
- Run the mappings and host the result in a triple store (Corese, GraphDB, ...).
- Write **3 competency questions** that show the integration of the 2 sources and cover different parts of the graph.
- Write the equivalent SPARQL queries and verify their results.

### Mission 3: query the graph in natural language with an LLM
- Prototype a translation from a natural-language question to SPARQL, using any LLM.
- **"The important is the method, not the results."**
- Run the 3 competency questions through the prototype.
- Discuss what works, what doesn't and why, and what could be improved.

### What to submit
- **Zip**: mapping file(s), RDF result file(s), code.
- **Report**:
  - the scenario (sources and how they are joined)
  - the pre-processing, justified: which difficulties it addresses
  - the RDF modeling choices, justified: vocabularies and IRI strategy
  - the 3 competency questions, and why they are interesting
  - the 3 SPARQL queries, with screenshots of their execution
  - the NL→SPARQL choices, justified, and a discussion of the results
- **"No GenAI fluff!"** The report is written by me, in my own words.

### Schedule
| Date | Content |
|---|---|
| 16/11 | Data integration intro, R2RML & RML, hands-on |
| 23/11 | Advanced RML (joins, functions?), hands-on |
| 30/11 | Hands-on, then **hand-written test 11h00–12h15** |

---

## 2. Tooling (from the hands-on slides)
- **RMLMapper** v8.1.0 (jar, needs **Java ≥ 21**) or Docker image `rmlio/rmlmapper-java`.
  - `java -jar rmlmapper.jar -m mapping.ttl -o output.ttl -s turtle`
  - or with a config file: `--configfile rml.properties`
- Known pain points (per the teacher): outdated docs (the **test cases** in the rmlmapper-java repo are the most up-to-date reference), poor error messages, and confusion between RML and "RML2" namespaces.
- **Verified locally (16/11):** `tools/rmlmapper.jar` (8.1.0-r380) runs on Java 21. Two gotchas:
  - Mapping files **must declare `@base`**, otherwise `<#TriplesMap>` fails with "Not a valid (absolute) IRI".
  - Legacy `rml:`/`ql:` mappings are accepted and translated internally to the new `http://w3id.org/rml/` namespace (you see it in the output prefixes).
- VS Code extensions: Mentor, Stardog RDF Grammars, Linked Data Extension.
- Triple store / SPARQL: Corese (GUI), GraphDB, YasGUI.
- Examples: https://rml.io/docs/rml/examples/ and `rmlmapper-java/src/test/resources`.

---

## 3. Decisions to make

Each decision is brainstormed before it is recorded. For each one, fill in: options considered, choice, **why**, and what I learned. The "why" becomes the report.

### D1. Topic and use case — `DECIDED`
**Recommend Coursera courses for a desired job.** Coursera courses × ESCO (occupation → essential/optional skills). The join is on **skill labels** (free text, no shared ID), so it needs an alignment onto ESCO skill IRIs.
Why ESCO over O*NET: it's an existing, widely used vocabulary with stable IRIs to reuse; essential vs optional skills stand in for "which skills actually matter"; it has hierarchies for jobs and skills. O*NET is the fallback if the skill match rate is too low.
Original idea included jobs "gotten / refused" per skill set. Public hiring-outcome data is scarce (privacy). The only candidate found is the Akkodis/AEQUITAS anonymized hiring dataset. Its Zenodo record (14194204) is **restricted** (request access); if that doesn't come through, drop the outcome angle.
Coursera source chosen: Kaggle `elvinrustam/coursera-dataset`, about 9.6k rows, clean and unclean CSVs, with a `skill_gain` skills column (column list seen on a mirror; to verify after download).
Earlier ideas (not decided):
- **EV charging stations (IRVE, data.gouv) × electric vehicles registered per commune (SDES)**. Join on the INSEE commune code. Use case: under-equipped communes.
- **Nobel laureates API × World Bank indicators**. Join on country code. Use case: R&D spending vs. laureates.
- **Open Repair Alliance repair events × iFixit API**. Join on product category, which has no shared ID and needs an alignment. Closest to the course's "RePair" scenario.
- Open Food Facts × Agribalyse. ⚠ Probably not independent: OFF already uses Agribalyse internally.

Questions to think about: Which topic actually interests me? Which one has a clean join key? Which one gives interesting modeling work (code lists, hierarchies, links)?

### D2. Concrete sources and access method — `DECIDED`
Coursera: Kaggle `elvinrustam/coursera-dataset`, clean CSV, local dump. ESCO: v1.2.1 JSON-LD dump read as plain JSON. See §5, 23/11.

### D3. Join strategy — `DECIDED` (revised 30/11, combined with V1_Ouss)
A Coursera skill is our own concept, **linked** to ESCO (not merged): RML join J2 over all Coursera skills on the normalized label. Pref-label match → `skos:closeMatch` (314), alt-label match → `skos:broadMatch` (220), ambiguous → no link (15). Fuzzy group match → `skos:relatedMatch` (weak, ~9/20 correct). Method A (same template) for all links inside Coursera. Before 30/11: same IRI by construction (merge). See §5, 30/11.

### D4. Pre-processing — `DECIDED`
Python (pandas) in `preprocess/`, no FnO. See §5, 23/11, and §6.

### D5. Vocabularies / ontologies — `DECIDED` (revised 30/11)
V1_Ouss's choice: Schema.org for courses, the ESCO ontology for occupations and skills (official IRIs), SKOS for code lists, hierarchy and links. No invented term. Before 30/11: own `cmas:` ontology (dropped). Open question for the teacher (§8).

### D6. IRI naming strategy — `DECIDED` (revised 30/11)
ESCO: official IRIs reused. Ours: `http://example.org/coursera/{course|provider|level|category|skill}/{key}`; courses keyed `{kind}/{name}`, skills and providers by label slug (suffix on collision).

### D7. Target RDF example — `DECIDED`
`model/target-example.ttl` (V1_Ouss's, extended with a broadMatch, a relatedMatch, multilingual labels and a crosswalk link); the build checks that all of it is in the graph.

### D8. RML mapping design — `DECIDED`
Legacy RML, 2 mapping files (CSV, JSONPath), language maps from the data, the cross-source join J2 (two parent maps: pref index, alt index).

### D9. Triple store — `DECIDED`: Corese
GUI for screenshots; corese-server is the HTTP SPARQL endpoint of the Mission 3 prototype. Built by the teacher's own lab (Wimmics).

### D10. Competency questions + SPARQL — `DECIDED`
4 CQs in `queries/cq*.rq` (recommendation, gaps + same group, coverage per category, beginner jobs from V1_Ouss), results in `queries/results/`, recomputed without RDF by `scripts/verify_results.py`.

### D11. NL→SPARQL method — `DECIDED`
Ollama qwen2.5:14b, 5 incremental stages scored against the gold queries (CQ1–3), run on corese-server. See §5, 30/11. Re-run needed on the combined graph.

### D12. Repo layout & workflow — `DECIDED`
`data/raw` (git-ignored), `data/clean`, `preprocess/`, `model/`, `mappings/`, `output/`, `queries/`, `nl2sparql/`, `report/`, `tools/` (jars, git-ignored).
The GitHub repo is **public**, so raw data (Kaggle/ESCO licences) and the course PDFs stay out of git. `data/raw/README.md` says how to download them.

---

## 4. Concepts to master (for the test and the report)

Check each off once I can explain it without notes.

- [ ] Data integration life cycle: discover → access → cleanse → model → transform → link → host → query
- [ ] Structural vs. semantic heterogeneity
- [ ] W3C Direct Mapping: table→class, row→resource, column→property, cell→object; its benefits and limits
- [ ] R2RML: TriplesMap, LogicalTable (tableName / sqlQuery), SubjectMap, PredicateObjectMap, ObjectMap
- [ ] Term maps: exactly one of `rr:column`/`rml:reference`, `rr:template`, `rr:constant`
- [ ] Shortcuts: `rr:class`, and `rr:subject`/`rr:predicate`/`rr:object`/`rr:graph` as constant maps; implicit typing
- [ ] Predicate-object maps: the Cartesian product of predicates × objects
- [ ] RML: LogicalSource, `rml:source`, `rml:referenceFormulation` (ql:CSV, ql:JSONPath, ql:XPath), `rml:iterator`
- [ ] The document-based iteration model (default iterators `$.*`, `/*`)
- [ ] Datatypes and language tags on object maps
- [ ] Joins between triples maps (`rr:parentTriplesMap`, `rr:joinCondition`), expected on 23/11
- [ ] Mapping values to controlled vocabularies (SKOS concepts): pre-processing vs. FnO vs. `owl:sameAs`
- [ ] FnO (functions in mappings), expected on 23/11
- [ ] SPARQL: basic graph patterns, OPTIONAL, FILTER, aggregates / GROUP BY, federated SERVICE

---

## 5. Decision log

(Filled in as decisions are made: date, decision, rationale, alternatives rejected.)

- **16/11 — Working mode: mixed.** I write the conceptual parts (hand-written Turtle, CQs, report). Claude drafts the code (pre-processing, NL→SPARQL) and explains it; I review and own it.
- **16/11 — LLM for Mission 3:** Claude (via Claude Code) first, Ollama as the local fallback.
- **16/11 — Report:** English, short (about 2 pages plus figures and screenshots). Only choices, reasons and evidence. No re-explaining course concepts.
- **16/11 — Topic:** Coursera (Kaggle `elvinrustam/coursera-dataset`) × ESCO (English, CSV, full dataset, no domain subset). See D1.
- **16/11 — Skill matching (to validate at the step-2 checkpoint):** exact match (after normalization) at the specific-skill level, fuzzy only at the skill-group level. Rationale: the precision you need grows with how specific the skill is. Unmatched Coursera skills are kept as our own SKOS concepts.
- **16/11 — Who writes what:** Claude drafts the RML mappings and gold SPARQL with every part explained; I rework them and own them. Before running each mapping, I predict the output of 2–3 of its parts (test practice). I write the hand-written Turtle, the CQ wording and the report.
- **16/11 — Deadline:** 30/11 (same day as the written test).
- **23/11 — ESCO source = the JSON-LD dump read as plain JSON** (two formats: Coursera CSV + ESCO JSON). Pre-processing (`preprocess/extract_esco.py`) keeps English only, flattens SKOS-XL labels, coerces string-or-list fields, tests `type` membership (random order), and drops 318 obsolete skills and 475 obsolete groups. 656 MB → 34 MB. ESCO's RDF is never loaded; `model/esco-model.rdf` is reading material only.
- **23/11 — Coursera cleaning** (`preprocess/clean_coursera.py`): 8,370 rows → 6,093 courses (dedupe by URL, categories merged). "Not specified" → missing. Four kinds (course / specialization / project / professional certificate); the same name can exist under two kinds, so the IRI key is `{kind}/{name}`. Duration → `PT{h}H`.
- **23/11 — Matching checkpoint:** exact match after normalization, 21.4% of skill mentions, 2,261 courses, about 19/20 correct. Rules: lowercase, `&`→and, edge punctuation, drop `(…)`, drop trailing " programming". Fuzzy matching against ESCO groups: about 9/20 correct → **rejected**, reported as a negative result. Akkodis dropped.
- **23/11 — MODEL v2: our own ontology + our own skill thesaurus.** No ESCO IRIs, no links to ESCO. Small ontology (RDFS/OWL) for types and properties + a SKOS thesaurus for skills (ontology for the schema, controlled vocabulary for the content). Skills from both sources are **merged by normalized label** into one concept (same key → same IRI). Parents = our 10 areas (Coursera categories) via `skos:broader`. ESCO skills reach an area through a hand-made crosswalk of ESCO groups to our areas; Coursera skills through the majority category of the courses that teach them. Rejected: OWL class per skill (what would the instances be? a course would "teach a class"; no synonyms), and query-time grouping over ESCO's hierarchy (ESCO-centric, not our model).
- **23/11 — ESCO alt-label match = narrower, not identity.** ESCO's alt labels mix synonyms with narrower terms ('Bash' is an alt label of 'computer programming'). A Coursera skill matching an ESCO **pref** label merges; one matching an **alt** label stays its own concept with `skos:broader` to the matched skill (220 links). Ambiguous matches (15) stay unlinked.
- **23/11 — Multilingual thesaurus: en, fr, es, zh, ar** (`preprocess/langs.py`). Course language is detected on title + description + skills. Non-Latin scripts are detected by their characters; a non-English verdict needs probability ≥ 0.95 on ≥ 40 characters, because half the courses have no description and short English titles were misread. 6,093 → 5,930 courses (pt 59, ja 20, ru 19… dropped). ESCO has en/es/fr/ar labels, so matching runs in every language. Labels: one prefLabel per language (SKOS rule, verified).
- **23/11 — Noise:** 502 "skills" that were whole bullet-point sentences were dropped (> 6 words or bullet start).
- **23/11 — data/clean/ is tracked in git** (so the mappings run without re-running Python). JSON written compact, so each file stays < 50 MB.
- **Numbers before 30/11 (own model):** 20,141 thesaurus skills (ESCO 13,939 · Coursera 6,487 · merged 285), 10 areas, 3,039 jobs, 126,051 job→skill requirements, 5,930 courses.
- **24/11 — Granularity (professor's rule): keep the most precise structure, hang the coarse one on its upper nodes.** ESCO's group tree is kept as our `cmas:SkillGroup` concepts (638 groups, 6,460 skill→skill and 13,723 skill→group links), and our 10 areas (Coursera's categories, the coarse structure) sit on top of it via the crosswalk. Chain: area > group > sub-group > skill > narrower Coursera skill. A crosswalk row on a child group (S5.1) adds a second parent (polyhierarchy).
- **24/11 — RML join only where it is cheap.** The join from job requirements to ESCO skills gave correct links but took 30 s per 1,000 rows (RMLMapper compares every child with all 13,939 parents), about 1 h for 126k. So requirements are resolved in Python and mapped with a template. The join is kept for the 220 Coursera-narrower links: CSV child → JSON parent across the two mapping files, a few seconds. Full build: 28 s.
- **24/11 — SPARQL engines:** `scripts/build.py` runs the gold queries with pyoxigraph (fast, standard SPARQL 1.1). They were cross-checked with Corese (`tools/corese-command.jar`, the teacher's engine): identical results. Screenshots: Corese GUI.
- **30/11 — Cleanup:** removed `profile_sources.py` (profiled raw CSVs; ESCO is JSON now), `model/esco-model.rdf` (unused), unused deps `rdflib` and `SPARQLWrapper`. `match_skills.py` kept as the evidence for the matching gate.
- **30/11 — Mission 3:** Ollama qwen2.5:14b (local, free; temperature 0, but NOT deterministic in practice, so 3 seeds per cell), queried through corese-server 4.5.0 (loaded with `-su` + SPARQL LOAD for the ontology: two `-l` race on a lock). 5 stages: zero-shot → +schema → +few-shot (on other questions, no gold leak) → +entity linking → +repair loop. Scored against the gold results.

- **30/11 — Branches combined (`v1_combined`).** Oussama (`V1_Ouss`) and I built the full pipeline in parallel from the same start. Kept his model: official ESCO IRIs + ESCO ontology, Schema.org for courses, Coursera skills as our own concepts LINKED to ESCO (`skos:closeMatch`), IRIs `http://example.org/coursera/...`, his RML join J2 over all skills, his count checks and target example, his beginner-jobs CQ (cq4), the pandas recomputation of the CQ answers, and his findings (provider-slug collision, "mindfulness" → "reflexion"). Kept mine: multilingual matching and labels, the alt label = narrower rule (now `skos:broadMatch`), ESCO's group tree + the crosswalk to Coursera's categories (now group `skos:broadMatch` category), my 3 CQs, the M3 pipeline. His fuzzy group match kept as a weak `skos:relatedMatch` (~9/20 correct, never counted as coverage). Dropped: own `cmas:` ontology, merge by construction. Open question for the teacher (§8).
- **Current numbers (30/11, combined):** 541,088 triples; 5,930 courses, 388 providers, 4,900 ratings; 6,516 Coursera skills (314 closeMatch, 220 broadMatch, 15 ambiguous, 434 fuzzy relatedMatch); 13,939 ESCO skills, 640 groups, 3,039 jobs, 126,051 requirements. RML run 32 min (J2).

## 6. Iteration log (data → schema → check → mismatch → revise)

Each round started from a *measured* mismatch (a count, a sample check or a failed assertion), not a guess. Most fixes landed in pre-processing or the target model, not in the RML: the mappings stay declarative and simple, and the data-dependent logic lives in tested Python.

| # | Trigger (measured) | Change to schema / mapping design | Impact |
|---|---|---|---|
| 1 | ESCO = 656 MB JSON-LD, 30 languages, SKOS-XL labels | Read as plain JSON; Python extraction → JSONPath mapping | 2 formats; 656 → 49 MB; ESCO's RDF unused |
| 2 | ESCO IRIs as the backbone = ESCO-centric (design review) | Own IRIs + own ontology, no links to ESCO | The integration is ours |
| 3 | Fuzzy match to ESCO groups ≈ 9/20 correct (checkpoint sample) | Fuzzy dropped; no closeMatch link type | No wrong links; a negative result |
| 4 | Top unmatched skills: "Python Programming", "Database (DBMS)" | Normalization: drop `(…)`, trailing " programming" | Coverage of skill mentions 18.6 → 21.4% |
| 5 | 8,370 rows / 6,093 URLs; 1,199 non-`/learn/` URLs (fail-fast check) | Dedupe by URL; key `{kind}/{name}`; `cmas:kind` | Unique course IRIs |
| 6 | "Data Analysis" → statistics, "Bash" → computer programming (spot check) | Alt-label match = own concept + `skos:broader` | 220 narrower links, no false identities |
| 7 | 18% of courses not in English; short English titles misdetected | Multilingual thesaurus; `rml:languageMap`; pref/alt files | es/fr/ar merge with ESCO (269 → 314 pref matches) |
| 8 | Keys `x-147` / `computer` / `-2`; rating 0 without reviews; 502 bullet-point sentences | Punctuation-insensitive normalization; label slugs + hashed keys; rating → missing; noise filter | Clean IRIs, honest averages |
| 9 | ESCO's 4-level tree flattened into 10 areas (granularity rule) | Keep ESCO groups + skill→skill links; areas on top groups; `cmas:SkillGroup` | area > group > skill > narrower Coursera skill |
| 10 | RML join: 30 s / 1,000 rows (≈ 1 h for 126k) | Requirements resolved in Python; join kept for the 220 cross-source links | Build 28 s; join still demonstrated |
| 11 | UK vs US spelling suspected ("visualisation") | Measured: +4 merged skills only → rule **not** added | Negative result; ESCO alt labels already cover it |
| 12 | CQ1 v1: every course tied at 1 essential skill; CQ2 v1: 99 s | CQ1 scores essential×2 + optional×1, job = data analyst; CQ2 split into two subqueries | Meaningful ranking; CQ2 < 1 s |
| 13 | Build checks (8): example ⊆ graph, SKOS rules, join, counts | All PASS; Corese = pyoxigraph results | Loop closed |
| 14 | M3 round 1: S3–S5 drop PREFIX lines; Corese returns 0 rows for an undefined prefix, no error; repair loop blind | Known prefixes declared automatically; unknown ones reported to the model; linking one-shot + dedupe | Archived in `nl2sparql/runs/round1` |
| 15 | M3 round 2: same prompt, temp 0, same seed → different answers; scorer gives 0 to right answers returned as IRIs | 3 seeds per cell; IRIs → labels before scoring | Archived in `nl2sparql/runs/round2` |
| 16 | M3 round 3 (45 runs) | — | Schema needed (S1 invents `coursera:`); few-shot fixes label case but over-applies `lang()`; linking unused by the model; repair fixes CQ1 (R 0.93), blind to wrong non-empty answers |
| 17 | Code review of `nl2sparql/`: prefix detector missed a prefix after `/` (property path); 1 of 45 runs affected (S2/CQ3 seed 1, failed for that reason) | Regex fixed (paths, comments); per-cell error handling, results saved after each cell; endpoint/linking failures logged, not silent | S2/CQ3 seed 1 re-run: now answers (1 wrong row); other 44 runs unaffected (checked on the logs) |
| 18 | Two branches, two designs (own ontology + merge vs ESCO ontology + links) | Combined on V1_Ouss's ESCO model; my matching rules become link types (pref → closeMatch, alt → broadMatch); J2 over all skills on an index of unambiguous ESCO labels | J2 = Python rules exactly (314 + 220, checked as sets); 8/8 checks; CQ1, CQ2 same answers as on my graph (CQ1: ties at the cut-off); CQ3 lower (a skill reaches a category only through the crosswalk now) |
| 19 | J2 over all 6,516 skills vs 167k parent labels: 32 min (RMLMapper nested loop) | Kept (decision: join logic in the mapping), cost reported | Build 32 min instead of 28 s |
| 20 | CQ2: 58 s in pyoxigraph (negation through the links, evaluated from the courses side); CQ3: 73 min in Corese | Negation written from the gap down; CQ3 computes the covered ESCO skills once | CQ2 0.1 s; CQ3 ~1 min in Corese, same numbers; Corese = pyoxigraph = pandas on all 4 CQs |

## 7. Model — the parts most likely to be revisited or challenged

1. **ESCO's ontology and IRIs, Coursera mapped onto them** (V1_Ouss). Compatible with the official ESCO; the cost is that the integration is ESCO-centric: a Coursera skill without an ESCO label stays outside the job logic.
2. **Coursera skill = our concept, linked, not merged.** Only ~8% of distinct Coursera skills get an exact link, and a label match is not proof of identity.
3. **closeMatch, not exactMatch**, for a pref-label match: exactMatch is transitive. Ambiguous labels (15) get no link at all.
4. **Alt-label match = broadMatch.** A heuristic: some of ESCO's alt labels are true synonyms, so a few of these should be closeMatch; and "mindfulness" lands under "reflexion" (an ESCO alt label that is wrong in context).
5. **Fuzzy = relatedMatch, ~9/20 correct.** Kept in the graph for completeness, never used by the queries' "covers" logic.
6. **Categories = Coursera's 10 + hand-made crosswalk** (`preprocess/area_crosswalk.csv`) as ESCO group `skos:broadMatch` category: we never add `skos:broader` to ESCO's concepts. Rows marked REVIEW are judgment calls.
7. **J2 over all skills** costs a full nested loop in RMLMapper (measured in §6); computing the links in Python would take seconds.
8. **IRI keys = slugs of labels** for skills and providers: readable, but they change if a label changes.

## 8. Open questions for the teacher

- **ESCO ontology or our own?** We reuse the ESCO ontology and ESCO's IRIs (V1_Ouss) and map Coursera onto it. The alternative was our own small ontology with Coursera and ESCO skills merged into one thesaurus (v1_Lohann, before 30/11). Which one does the course expect?
