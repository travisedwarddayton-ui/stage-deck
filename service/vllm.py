"""vLLM coder telemetry — polls the Prometheus /metrics endpoint on :8000.

Graceful when the coder is stopped (it is, while the deck owns the GPU):
returns {ok: False} so the overlay shows "coder offline".
"""
from __future__ import annotations

import re
import time
from typing import Any

import httpx

VLLM_URL = "http://localhost:8000/metrics"

# Prometheus counters we care about; we diff them across samples for rates.
_PROM = {
    "prompt_tok": "vllm:prompt_tokens_total",
    "gen_tok": "vllm:generation_tokens_total",
    "running": "vllm:num_requests_running",
    "waiting": "vllm:num_requests_waiting",
}
_last: dict[str, Any] = {"ts": None, "gen_tok": None, "prompt_tok": None}


def _scrape(text: str, metric: str) -> float | None:
    # match `metric{...} value` or `metric value`, summing label series
    total = 0.0
    found = False
    for m in re.finditer(rf"^{re.escape(metric)}(\{{[^}}]*\}})?\s+([0-9.eE+-]+)$", text, re.M):
        try:
            total += float(m.group(2))
            found = True
        except ValueError:
            pass
    return total if found else None


async def sample() -> dict[str, Any]:
    now = time.time()
    try:
        async with httpx.AsyncClient(timeout=1.5) as c:
            r = await c.get(VLLM_URL)
            r.raise_for_status()
            text = r.text
    except Exception:
        _last["ts"] = None
        return {"type": "vllm", "ok": False, "ts": now}

    vals = {k: _scrape(text, m) for k, m in _PROM.items()}
    gen_rate = None
    if _last["ts"] and vals["gen_tok"] is not None and _last["gen_tok"] is not None:
        dt = now - _last["ts"]
        if dt > 0:
            gen_rate = max(0.0, (vals["gen_tok"] - _last["gen_tok"]) / dt)
    _last.update(ts=now, gen_tok=vals["gen_tok"], prompt_tok=vals["prompt_tok"])
    return {
        "type": "vllm",
        "ok": True,
        "tokens_per_s": round(gen_rate, 1) if gen_rate is not None else 0.0,
        "running": int(vals["running"]) if vals["running"] is not None else 0,
        "waiting": int(vals["waiting"]) if vals["waiting"] is not None else 0,
        "ts": now,
    }
