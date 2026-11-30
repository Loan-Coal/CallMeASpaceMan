"""SPARQL over HTTP to corese-server. Errors are returned, not raised: the repair loop feeds them to the LLM."""

from __future__ import annotations

import http.client
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from config import ENDPOINT, QUERY_TIMEOUT_S


@dataclass(frozen=True)
class Result:
    ok: bool
    columns: tuple[str, ...] = ()
    rows: tuple[tuple[str, ...], ...] = field(default=())
    error: str = ""
    seconds: float = 0.0


def query(sparql: str, timeout: int = QUERY_TIMEOUT_S) -> Result:
    data = urllib.parse.urlencode({"query": sparql}).encode()
    request = urllib.request.Request(ENDPOINT, data=data,
                                     headers={"Accept": "application/sparql-results+json"})
    start = time.time()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", "replace")[:800]
        return Result(False, error=f"HTTP {err.code}: {detail}", seconds=time.time() - start)
    except (OSError, http.client.HTTPException) as err:   # URLError, timeouts, dropped connections
        return Result(False, error=f"no answer from endpoint: {err}", seconds=time.time() - start)
    return parse(body, time.time() - start)


def parse(body: str, seconds: float) -> Result:
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        return Result(False, error=f"not SPARQL JSON: {body[:800]}", seconds=seconds)
    if "boolean" in payload:
        return Result(True, ("boolean",), ((str(payload["boolean"]).lower(),),), seconds=seconds)
    try:
        columns = tuple(payload["head"].get("vars", []))
        rows = tuple(tuple(b.get(c, {}).get("value", "") for c in columns) for b in payload["results"]["bindings"])
    except (KeyError, TypeError, AttributeError):
        return Result(False, error=f"not SPARQL results: {body[:800]}", seconds=seconds)
    return Result(True, columns, rows, seconds=seconds)
