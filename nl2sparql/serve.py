"""Start corese-server with the graph and the ontology, then wait until the endpoint answers.

Usage:  .venv/Scripts/python nl2sparql/serve.py      (Ctrl+C stops the server)

Two -l options race on a read lock (the 2nd file is not loaded), so the ontology is added with a
SPARQL LOAD once the graph is in. LOAD of a local file needs super-user mode (-su); -lh binds to localhost.
"""

from __future__ import annotations

import subprocess
import sys
import time
import urllib.parse
import urllib.request

from config import ENDPOINT, ROOT
from endpoint import query

JAR = ROOT / "tools" / "corese-server.jar"
GRAPH = ROOT / "output" / "graph.ttl"
ONTOLOGY = ROOT / "ontology" / "cmas.ttl"
EXPECTED_TRIPLES = 564_932
STARTUP_TIMEOUT_S = 300


def wait_ready(server: subprocess.Popen) -> None:
    deadline = time.time() + STARTUP_TIMEOUT_S
    while time.time() < deadline:
        if server.poll() is not None:
            sys.exit(f"corese-server exited with code {server.returncode}")
        if query("ASK {}", timeout=5).ok:
            return
        time.sleep(2)
    server.terminate()
    sys.exit("corese-server did not answer in time")


def load_ontology() -> None:
    data = urllib.parse.urlencode({"update": f"LOAD <{ONTOLOGY.as_uri()}>"}).encode()
    with urllib.request.urlopen(urllib.request.Request(ENDPOINT, data=data), timeout=60) as response:
        response.read()


def triple_count() -> int:
    result = query("SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }")
    return int(result.rows[0][0]) if result.ok else -1


def main() -> None:
    server = subprocess.Popen(["java", "-Xmx6g", "-jar", str(JAR), "-lh", "-su", "-p", "8080", "-l", str(GRAPH)],
                              cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:                                  # never leave the Java process running on :8080
        wait_ready(server)
        load_ontology()
        count = triple_count()
        status = "OK" if count == EXPECTED_TRIPLES else f"expected {EXPECTED_TRIPLES:,}"
        print(f"corese-server ready at {ENDPOINT}: {count:,} triples ({status})", flush=True)
        server.wait()
    except KeyboardInterrupt:
        pass
    finally:
        server.terminate()


if __name__ == "__main__":
    main()
