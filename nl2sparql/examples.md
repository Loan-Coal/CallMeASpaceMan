# Few-shot examples (stage S3+)
Questions chosen to differ from the competency questions (no leak of the gold queries), while showing the
graph's patterns: label lookup with a language tag, the Coursera -> ESCO links, the ESCO hierarchy,
requirements, aggregation, code lists.
Each query is run by `evaluate.py --check-examples` before use.

### Q: Which skills does the course "Python for Everybody Specialization" teach?
```sparql
SELECT ?skill WHERE {
  ?course a schema:Course ; schema:name "Python for Everybody Specialization"@en ;
          schema:teaches ?s .
  ?s skos:prefLabel ?skill . FILTER (lang(?skill) = "en")
}
```

### Q: Which jobs require project management as an essential skill?
```sparql
SELECT ?job WHERE {
  ?s a esco:Skill ; skos:prefLabel "project management"@en .
  ?j esco:relatedEssentialSkill ?s ; skos:prefLabel ?job . FILTER (lang(?job) = "en")
}
```

### Q: Which ESCO skills are below "computer programming" in the hierarchy, and how many courses teach each?
```sparql
SELECT ?skill (COUNT(DISTINCT ?course) AS ?courses) WHERE {
  ?top a esco:Skill ; skos:prefLabel "computer programming"@en .
  ?s skos:broader+ ?top ; skos:prefLabel ?skill . FILTER (lang(?skill) = "en")
  OPTIONAL { ?course schema:teaches/(skos:closeMatch|skos:broadMatch) ?s }
}
GROUP BY ?skill ORDER BY DESC(?courses)
```

### Q: For each provider, how many advanced courses does it offer in the Health category?
```sparql
SELECT ?provider (COUNT(?course) AS ?n) WHERE {
  ?course schema:educationalLevel level:advanced ; schema:about category:health ; schema:provider ?p .
  ?p schema:name ?provider .
}
GROUP BY ?provider ORDER BY DESC(?n)
```
