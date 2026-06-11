"""GPU + system telemetry via NVML.

Reuses the pynvml pattern from /mnt/projects/dev/hivemind/monitor_resources.py.
Falls back gracefully if NVML is unavailable.
"""
from __future__ import annotations

import os
import time
from typing import Any

try:
    import warnings

    warnings.filterwarnings("ignore", message=".*pynvml package is deprecated.*")
    import pynvml

    pynvml.nvmlInit()
    _H = pynvml.nvmlDeviceGetHandleByIndex(0)
    _NAME = pynvml.nvmlDeviceGetName(_H)
    if isinstance(_NAME, bytes):
        _NAME = _NAME.decode()
    _OK = True
except Exception:  # pragma: no cover
    _OK = False
    _NAME = "GPU"


def _procs() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    try:
        for p in pynvml.nvmlDeviceGetComputeRunningProcesses(_H):
            name = "?"
            try:
                name = os.path.basename(
                    open(f"/proc/{p.pid}/comm").read().strip() or "?"
                )
            except Exception:
                pass
            out.append(
                {"pid": p.pid, "name": name, "mem_mb": (p.usedGpuMemory or 0) // (1024 * 1024)}
            )
    except Exception:
        pass
    return sorted(out, key=lambda x: -x["mem_mb"])[:6]


def sample() -> dict[str, Any]:
    """One GPU snapshot as a plain dict (also used by /metrics)."""
    if not _OK:
        return {"type": "gpu", "ok": False, "name": _NAME, "ts": time.time()}
    util = pynvml.nvmlDeviceGetUtilizationRates(_H)
    mem = pynvml.nvmlDeviceGetMemoryInfo(_H)
    try:
        temp = pynvml.nvmlDeviceGetTemperature(_H, pynvml.NVML_TEMPERATURE_GPU)
    except Exception:
        temp = None
    try:
        power = pynvml.nvmlDeviceGetPowerUsage(_H) / 1000.0
        plimit = pynvml.nvmlDeviceGetEnforcedPowerLimit(_H) / 1000.0
    except Exception:
        power = plimit = None
    return {
        "type": "gpu",
        "ok": True,
        "name": _NAME,
        "util": util.gpu,
        "mem_util": util.memory,
        "mem_used_mb": mem.used // (1024 * 1024),
        "mem_total_mb": mem.total // (1024 * 1024),
        "mem_pct": round(100 * mem.used / mem.total, 1),
        "temp_c": temp,
        "power_w": round(power, 1) if power is not None else None,
        "power_limit_w": round(plimit) if plimit is not None else None,
        "procs": _procs(),
        "ts": time.time(),
    }
