# Rebuild everything from the raw downloads (Windows PowerShell, from the project root).
# Needs: Java >= 21, Python with requirements.txt, the raw files placed as data/raw/README.md says,
#        tools/rmlmapper-8.1.0-r380-all.jar and tools/corese-command-standalone.jar.
# Time: about 12 min (10 of them for the RML join J2, see report notes).
$ErrorActionPreference = "Stop"

Write-Host "1/5 pre-processing"
python preprocess/extract_esco.py
python preprocess/clean_coursera.py
python preprocess/match_skills.py

Write-Host "2/5 RML -> RDF (RMLMapper)"
New-Item -ItemType Directory -Force output | Out-Null
java -Xmx6g -jar tools/rmlmapper-8.1.0-r380-all.jar -m mappings/coursera.rml.ttl mappings/esco.rml.ttl -o output/coursera-esco.ttl -s turtle

Write-Host "3/5 check the RDF against the hand-written target and the CSV counts"
python mappings/check_output.py

Write-Host "4/5 competency questions (Corese)"
New-Item -ItemType Directory -Force results | Out-Null
foreach ($q in "cq1-courses-for-a-job", "cq2-jobs-for-beginners", "cq3-skill-areas") {
    java -Xmx6g -jar tools/corese-command-standalone.jar query -i output/coursera-esco.ttl -q "queries/$q.rq" -r csv -o "results/$q.csv"
}
python queries/verify_results.py

Write-Host "5/5 NL -> SPARQL (needs ANTHROPIC_API_KEY in .env, or use --backend ollama)"
python nl2sparql/nl2sparql.py --backend anthropic
