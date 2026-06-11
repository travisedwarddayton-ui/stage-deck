"""Demo LangGraph that drives the live overlay — a realistic multi-stage pipeline
with synthetic (LLM-free, GPU-free) node bodies so it runs anywhere and is safe
while the coder owns... er, while the coder is stopped. Shows the overlay lighting
up stage-by-stage. Real graphs opt in identically with one `run_with_deck` line.

    STAGE_DECK=1 .venv/bin/python emitter/demo_pipeline.py
"""
from __future__ import annotations

import time
from typing import Annotated, TypedDict
import operator

from langgraph.graph import StateGraph, START, END

from stage_emitter import run_with_deck_sync


class S(TypedDict, total=False):
    trace: Annotated[list, operator.add]


# a believable analysis pipeline (linear DAG)
STAGES = [
    "load_sources", "extract_claims", "build_evidence_map", "draft_thesis",
    "generate_arguments", "counter_check", "score_fidelity", "derive_findings",
    "synthesise", "persist",
]


def _mk(stage: str):
    def _node(state: S) -> dict:
        time.sleep(1.1)  # visible dwell so the animation is watchable
        return {"trace": [f"{stage} ok"]}
    return _node


def build():
    g = StateGraph(S)
    for s in STAGES:
        g.add_node(s, _mk(s))
    g.add_edge(START, STAGES[0])
    for a, b in zip(STAGES, STAGES[1:]):
        g.add_edge(a, b)
    g.add_edge(STAGES[-1], END)
    return g.compile()


if __name__ == "__main__":
    print("running demo pipeline through the deck…")
    out = run_with_deck_sync(build(), {"trace": []}, name="analysis-pipeline")
    print("done:", out)
