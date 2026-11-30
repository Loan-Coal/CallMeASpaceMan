# Few-shot examples (stage S3+)
Questions chosen to differ from the 3 competency questions (no leak of the gold queries), while showing the
graph's patterns: label lookup with a language tag, the skill hierarchy, requirements, aggregation, code lists.
Each query is run by `evaluate.py --check-examples` before use.

### Q: Which skills does the course "Python for Everybody Specialization" teach?
```sparql
SELECT ?skill WHERE {
  ?course a cmas:Course ; rdfs:label "Python for Everybody Specialization"@en ;
          cmas:teaches ?s .
  ?s skos:prefLabel ?skill . FILTER (lang(?skill) = "en")
}
```

### Q: Which jobs require project management as an essential skill?
```sparql
SELECT ?job WHERE {
  ?s a cmas:Skill ; skos:prefLabel "project management"@en .
  ?j cmas:requiresEssentialSkill ?s ; skos:prefLabel ?job . FILTER (lang(?job) = "en")
}
```

### Q: Which skills are below the skill "computer programming" in the hierarchy, and how many courses teach each?
```sparql
SELECT ?skill (COUNT(DISTINCT ?course) AS ?courses) WHERE {
  ?top a cmas:Skill ; skos:prefLabel "computer programming"@en .
  ?s skos:broader+ ?top ; skos:prefLabel ?skill . FILTER (lang(?skill) = "en")
  OPTIONAL { ?course cmas:teaches ?s }
}
GROUP BY ?skill ORDER BY DESC(?courses)
```

### Q: For each provider, how many advanced courses does it offer in the Health area?
```sparql
SELECT ?provider (COUNT(?course) AS ?n) WHERE {
  ?course cmas:level level:advanced ; cmas:inArea area:health ; cmas:offeredBy ?p .
  ?p rdfs:label ?provider .
}
GROUP BY ?provider ORDER BY DESC(?n)
```
