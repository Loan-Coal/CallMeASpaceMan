"""Ollama call (local qwen2.5:14b, temperature 0, given seed) and SPARQL extraction from the answer."""

from __future__ import annotations

import json
import re
import urllib.request

from config import LLM_OPTIONS, LLM_TIMEOUT_S, MODEL, OLLAMA

FENCE = re.compile(r"```(?:sparql)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)
QUERY_START = re.compile(r"\b(PREFIX|SELECT|ASK|CONSTRUCT|DESCRIBE)\b", re.IGNORECASE)


def generate(prompt: str, seed: int) -> str:
    options = {**LLM_OPTIONS, "seed": seed}
    body = json.dumps({"model": MODEL, "prompt": prompt, "stream": False, "options": options}).encode()
    request = urllib.request.Request(OLLAMA, data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=LLM_TIMEOUT_S) as response:
            return json.loads(response.read())["response"]
    except (OSError, ValueError, KeyError) as err:
        raise RuntimeError(f"Ollama call failed ({MODEL}): {err}") from err


def extract_sparql(answer: str) -> str:
    """Last fenced block if any (models often show a draft first), else from the first query keyword."""
    blocks = FENCE.findall(answer)
    if blocks:
        return blocks[-1].strip()
    match = QUERY_START.search(answer)
    return answer[match.start():].strip() if match else answer.strip()


def extract_json_list(answer: str) -> list[str]:
    match = re.search(r"\[.*?\]", answer, re.DOTALL)
    if not match:
        return []
    try:
        items = json.loads(match.group(0))
    except json.JSONDecodeError:
        return []
    return [str(item).strip() for item in items if str(item).strip()]
