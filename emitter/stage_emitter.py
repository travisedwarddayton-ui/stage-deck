"""stage-deck emitter — make any LangGraph run light up the live overlay.

Opt-in, non-invasive, dependency-light (just httpx). Wrap a run site:

    from stage_emitter import run_with_deck            # async graphs
    final = await run_with_deck(compiled_graph, state, name="my-pipeline")

    from stage_emitter import run_with_deck_sync       # sync graphs
    final = run_with_deck_sync(compiled_graph, state, name="my-pipeline")

When STAGE_DECK != "1" (or the service is down) it transparently falls back to a
plain .ainvoke/.invoke, so it's safe to leave in production code.

Mechanism: POST the graph topology once (from compiled_graph.get_graph()), then
stream per-node execution via .astream/.stream(stream_mode="updates") and POST a
{type:"node"} event as each stage fires. Mirrors framework-graph/animate_run.py.
"""
from __future__ import annotations

import os
from typing import Any

import httpx

DECK_URL = os.environ.get("STAGE_DECK_URL", "http://localhost:8009/ingest")
ENABLED = os.environ.get("STAGE_DECK", "0") == "1"
_TIMEOUT = 0.6


def _post(payload: dict[str, Any]) -> None:
    try:
        httpx.post(DECK_URL, json=payload, timeout=_TIMEOUT)
    except Exception:
        pass  # the deck is a passive observer; never break the graph run


def _topology(compiled, name: str) -> None:
    nodes: list[str] = []
    edges: list[list[str]] = []
    try:
        g = compiled.get_graph()
        nodes = [n for n in g.nodes if not str(n).startswith("__")]
        for e in g.edges:
            s, t = str(e.source), str(e.target)
            if not s.startswith("__") and not t.startswith("__"):
                edges.append([s, t])
    except Exception:
        pass
    _post({"type": "topology", "name": name, "nodes": nodes, "edges": edges})


def _emit_chunk(chunk: Any) -> None:
    if isinstance(chunk, dict):
        for node, delta in chunk.items():
            if str(node).startswith("__"):
                continue
            keys = list(delta.keys()) if isinstance(delta, dict) else []
            _post({"type": "node", "node": str(node), "keys": keys})


async def run_with_deck(compiled, state, *, name: str, config=None):
    if not ENABLED:
        return await compiled.ainvoke(state, config)
    _topology(compiled, name)
    final: Any = None
    async for chunk in compiled.astream(state, config, stream_mode="updates"):
        _emit_chunk(chunk)
        final = chunk
    _post({"type": "done", "name": name})
    return final


def run_with_deck_sync(compiled, state, *, name: str, config=None):
    if not ENABLED:
        return compiled.invoke(state, config)
    _topology(compiled, name)
    final: Any = None
    for chunk in compiled.stream(state, config, stream_mode="updates"):
        _emit_chunk(chunk)
        final = chunk
    _post({"type": "done", "name": name})
    return final
