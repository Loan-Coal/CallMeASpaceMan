"""Start corese-server with the graph, then wait until the endpoint answers.

Usage:  .venv/Scripts/python nl2sparql/serve.py      (Ctrl+C stops the server)

-lh binds to localhost. The graph is one file (no separate ontology: we reuse Schema.org, ESCO and SKOS).
"""

from __future__ import annotations

import subprocess
import sys
import time

from config import ENDPOINT, ROOT
from endpoint import query

JAR = ROOT / "tools" / "corese-server.jar"
GRAPH = ROOT / "output" / "graph.ttl"
EXPECTED_TRIPLES = None   # set after the first build (printed by scripts/build.py)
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


def triple_count() -> int:
    result = query("SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }")
    return int(result.rows[0][0]) if result.ok else -1


def main() -> None:
    server = subprocess.Popen(["java", "-Xmx6g", "-jar", str(JAR), "-lh", "-p", "8080", "-l", str(GRAPH)],
                              cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:                                  # never leave the Java process running on :8080
        wait_ready(server)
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
