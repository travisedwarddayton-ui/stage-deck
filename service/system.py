"""CPU + RAM telemetry from /proc (no extra deps)."""
from __future__ import annotations

import time
from typing import Any

_prev = {"total": 0, "idle": 0}


def _cpu_pct() -> float | None:
    try:
        with open("/proc/stat") as f:
            parts = f.readline().split()[1:]
        vals = [int(x) for x in parts]
        idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
        total = sum(vals)
        dt = total - _prev["total"]
        di = idle - _prev["idle"]
        _prev.update(total=total, idle=idle)
        if dt <= 0:
            return None
        return round(100.0 * (dt - di) / dt, 1)
    except Exception:
        return None


def sample() -> dict[str, Any]:
    mem_total = mem_avail = None
    try:
        info = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, v = line.split(":", 1)
                info[k] = int(v.strip().split()[0])  # kB
        mem_total = info.get("MemTotal", 0) // 1024
        mem_avail = info.get("MemAvailable", 0) // 1024
    except Exception:
        pass
    used_pct = None
    if mem_total:
        used_pct = round(100.0 * (mem_total - (mem_avail or 0)) / mem_total, 1)
    try:
        load1 = open("/proc/loadavg").read().split()[0]
    except Exception:
        load1 = None
    return {
        "type": "system",
        "cpu_pct": _cpu_pct(),
        "mem_used_mb": (mem_total - mem_avail) if (mem_total and mem_avail is not None) else None,
        "mem_total_mb": mem_total,
        "mem_pct": used_pct,
        "load1": load1,
        "ts": time.time(),
    }
