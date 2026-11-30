# Report notes: facts, choices and evidence (to be written up in your own words)

The course asks for a report written by the student ("No GenAI fluff!"). These notes list the
choices, the reason for each and the measured evidence. Turn them into your 2-page report.

## 1. Scenario

- Use case: recommend Coursera courses for a desired job.
- Source 1: Coursera (Kaggle `elvinrustam/coursera-dataset`, `CourseraDataset-Clean.csv`), CSV, 8,370 rows.
- Source 2: ESCO v1.2.1, classification, JSON-LD, 656 MB, 20,130 nodes. Read as plain JSON.
- Independent: Kaggle scrape of coursera.org vs European Commission classification. Real data, local dumps.
- Join key: skill labels. No shared identifier exists, so the labels are normalized the same way on both
  sides (`textnorm.py`) and joined by an RML join (J2).
- Integration path used by every query:
  `course -schema:teaches-> Coursera skill -skos:closeMatch-> ESCO skill <-esco:relatedEssentialSkill- occupation`

## 2. Pre-processing (each line = a difficulty and its fix)

Coursera (`clean_coursera.py`)
- Same course repeated once per category: 8,370 rows, 6,093 distinct URLs. Fix: one row per URL, categories in `course_category.csv` (8,370 course-category rows, 10 categories).
- "Not specified" used as a value. Fix: empty, so RML emits no triple (856 courses have no level).
- Several skills in one cell ("A, B, C"). Fix: `course_skill.csv`, one row per (course, skill): 18,362 rows.
- Rating "0.0" always with 0 reviews (1,068 courses) = not rated, not "rated 0/5". Fix: missing; rated courses in `rating.csv` (5,025) because RML cannot filter rows.
- Duration as a float. Fix: ISO 8601 `PT20H`, typed `xsd:duration`.
- Course key: the URL name alone is not unique across the 4 kinds. Fix: IRI key `{kind}/{name}`.
- Skill key: the slug is not unique ("C++" and "C#" both give `c`, Chinese labels give an empty slug). Fix: slug + 8-char hash of the normalized label when needed (250 of 7,271 skills).

ESCO (`extract_esco.py`)
- 656 MB in one document, too big for RMLMapper's in-memory JSONPath. Fix: keep what we map: 32.8 MB.
- 28 languages. Fix: English only (Coursera is English).
- Labels are SKOS-XL objects, one per language, at no fixed position. Fix: flatten to plain strings.
- A field is sometimes a string, sometimes a list (skill `broader`: 9,180 strings, 4,759 lists). Fix: always a list, so `broader[*]` works everywhere.
- 318 obsolete skills, 7 obsolete occupations. Fix: released only.
- Occupation-skill links stored 3 times and the copies disagree (18,059 links missing from `hasAssociation`). Fix: occupation-side lists only (126,051 links).

Skill alignment (`match_skills.py`), measured
- Exact label match: 21.4% of the 18,362 skill mentions, 6.6% of the 7,271 distinct skills, 2,261 courses with at least 1 exact ESCO skill.
- Fuzzy match (rapidfuzz WRatio >= 90) on skill GROUPS only, when no exact match: +9.1% of mentions.
- 31 Coursera skills match several ESCO skills (ambiguous labels): all links are kept.
- Top unmatched: Data Visualization (116), Leadership (99), AI (66), Microsoft Excel (59), Linux (58).

## 3. RDF modeling

Vocabularies
- Schema.org for courses: `schema:Course`, `name`, `url`, `provider` (`Organization`), `educationalLevel`, `timeRequired`, `aggregateRating` (`AggregateRating`: `ratingValue`, `reviewCount`), `about`, `teaches`. Reason: the standard for learning resources; `teaches` exists exactly for "what this course teaches".
- ESCO ontology for occupations and skills: `esco:Occupation`, `esco:Skill`, `esco:relatedEssentialSkill`, `esco:relatedOptionalSkill`, `esco:skillType`. Reason: reuse the source's own model, our graph stays compatible with the official ESCO.
- SKOS for every code list and for the alignment: `skos:Concept`, `prefLabel`, `altLabel`, `broader`, `inScheme`, `closeMatch`, `broadMatch`.
- No new term invented.

IRI strategy
- ESCO resources keep their official IRIs (`http://data.europa.eu/esco/...`): reuse, stable, dereferenceable.
- Our resources: `http://example.org/coursera/{type}/{key}`: `course/{kind}/{name}`, `course/{kind}/{name}/rating`, `provider/{slug}`, `level/{level}`, `category/{slug}`, `skill/{skill_id}`.
- Keys come from identifiers (the course URL), never from free text that can change, except the skill and provider slugs (no identifier exists).
- Categories and levels become IRIs (concepts), not strings: they are codes.

Coursera skill vs ESCO skill: 2 concepts, linked, not merged
- A Coursera skill is our own `skos:Concept`; it is linked to ESCO by `skos:closeMatch` (same normalized label) or `skos:broadMatch` (fuzzy match on a group).
- Why not the same IRI (method A): only 6.6% of skills match, and a label match is not proof of identity.
- Why `closeMatch` and not `exactMatch`: `exactMatch` is transitive; with 31 ambiguous labels it would wrongly make different ESCO skills equivalent.

Links between triples maps
- Method A (same template): course -> provider, level, category, rating, Coursera skill.
- Method B (RML join J2, `rr:parentTriplesMap` + `rr:joinCondition`): Coursera skill (child `norm_skill`) -> ESCO skill (parent `$.skillLabels[*]`, `norm`).

## 4. Mapping run and checks

- RMLMapper 8.1.0 (r380), both mapping files in one run: 430,760 distinct triples, 27 MB Turtle.
- `check_output.py`: 12 counts recomputed from the CSV/JSON all match (e.g. 510 closeMatch = the 510 expected exact links, 126,051 occupation-skill links), and the 41 triples of the hand-written `model/target-example.ttl` are all in the output.
- Cost of the RML join: 9 min 54 s with J2, 9 s without it. RMLMapper compares every child row with every parent row: 7,271 x 100,308 = 729 million comparisons. Lesson: a join on a large parent is expensive; computing the link in pre-processing (method A) would take seconds, but J2 keeps the join logic in the mapping.

## 5. Competency questions (Corese 4.6.2 command line, results in `results/`)

All 3 need both sources; each touches a different part of the graph.

- CQ1 (`cq1-courses-for-a-job.rq`): which courses best prepare for "data analyst"? Ranks courses by the number of the job's essential skills they teach. Parts: occupation, J2 links, courses, provider, level, rating. Top: Splunk Search Expert 103 (4 skills, rating 4.8). Why interesting: it is the use case itself, a recommendation that neither source can give alone.
- CQ2 (`cq2-jobs-for-beginners.rq`): for which jobs do beginner courses rated >= 4.5 teach the most essential skills? Reverse direction, filters on level and rating, aggregation over all 3,039 occupations, subqueries. Top: numerical tool and process control programmer (15 of 51 essential skills, 29%, 173 courses). Why: even the 10 best-covered jobs reach at most 35% of their essential skills.
- CQ3 (`cq3-skill-areas.rq`): which second-level areas of the ESCO skills hierarchy does Coursera cover best? Uses both link types and property paths (`broader+`, `broader*`). Top: ICTs (946 courses), business, administration and law (702). Why: uses the ESCO hierarchy and the fuzzy links that CQ1 and CQ2 ignore.
- Verification: `queries/verify_results.py` recomputes the 3 answers with pandas, without RDF: same rows and numbers.
- Query tuning: the first CQ3 ran in 5 min; evaluating the paths once per distinct Coursera skill (subquery with DISTINCT) instead of once per course-skill pair brought it to 8 s, same result.

## 6. NL -> SPARQL (`nl2sparql/nl2sparql.py`)

- Method: 5 cumulative variants. v0 zero-shot, v1 + schema extracted from the graph by a SPARQL query, v2 + entity linking (question n-grams looked up in the graph labels: "data analyst" -> occupation IRI, "beginner" -> level IRI), v3 + 3 few-shot examples on other questions (no leakage of the CQs), v4 + execute-and-repair (error or empty result sent back, 2 more tries).
- Evaluation: executes? non-empty? answer F1 on the main answer column of the gold result, share of gold rows found with all their values.
- LLM: Claude through the Anthropic API (temperature 0); Ollama as the local alternative.
- Results: see `nl2sparql/runs/<backend>/summary.csv` once run (needs an API key).
- Expected discussion points: v0 cannot know our IRIs and vocabularies; entity linking matters for labels with language tags (`"data analyst"@en`); CQ3 needs the hierarchy roots, which only the schema notes explain.

## 7. Limitations (honest list)

- Only 21.4% of skill mentions reach ESCO exactly: CQ answers are lower bounds.
- Label equality can be wrong in context ("mindfulness" is an ESCO synonym of "reflexion").
- Co-provided courses: the provider slug drops non-Latin names, so 2 providers merge with a co-provider ("Fudan University, ...").
- Coursera labels have no language tag (some are Chinese, Spanish...), ESCO labels are `@en`.

## Screenshots to take (Corese GUI)

1. Load `output/coursera-esco.ttl` (show the triple count).
2. Each of the 3 queries with its result table.
3. One NL -> SPARQL run log (`nl2sparql/runs/anthropic/v4/cq1.log`).
