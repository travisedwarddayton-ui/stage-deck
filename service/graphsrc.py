"""Parse the user's dev-framework DETAIL viewer (graphviz SVG) into positioned nodes.

Crucially we REUSE graphviz's layout: every node ships with its (x, y, w, h) box so
the overlay can draw glass tiles exactly where graphviz placed them — clean,
non-overlapping, consistent parent/child structure — instead of re-simulating.
"""
from __future__ import annotations

import html
import re
from typing import Any

import httpx

SVG_URL = "http://deathstar:8090/detail.svg"

_NODE = re.compile(r'<g id="[^"]*" class="node">(.*?)</g>', re.S)
_TITLE = re.compile(r"<title>(.*?)</title>", re.S)
_TEXT = re.compile(r"<text[^>]*>(.*?)</text>", re.S)
_SHAPE = re.compile(r'<(?:path|polygon|ellipse)[^>]*\b(?:d|points|cx)="([^"]*)"', re.S)
_EDGE = re.compile(r'class="edge">\s*<title>(.*?)</title>', re.S)
_TRANSLATE = re.compile(r"translate\(([\d.+-]+)[ ,]+([\d.+-]+)\)")
_NUM = re.compile(r"-?\d+(?:\.\d+)?")

_cache: dict[str, Any] = {"data": None}


def _is_pseudo(n: str) -> bool:
    return n in ("__start__", "__end__") or n.endswith(":__start__") or n.endswith(":__end__")


def _bbox(shape: str):
    nums = [float(x) for x in _NUM.findall(shape)]
    if len(nums) < 4:
        return None
    xs, ys = nums[0::2], nums[1::2]
    return min(xs), min(ys), max(xs), max(ys)


def _parse(svg: str) -> dict[str, Any]:
    m = _TRANSLATE.search(svg)
    tx, ty = (float(m.group(1)), float(m.group(2))) if m else (0.0, 0.0)

    nodes, pos = [], {}
    for body in _NODE.findall(svg):
        tm = _TITLE.search(body)
        if not tm:
            continue
        name = html.unescape(tm.group(1)).strip()
        sm = _SHAPE.search(body)
        bb = _bbox(sm.group(1)) if sm else None
        if not bb:
            continue
        x0, y0, x1, y1 = bb
        cx, cy = (x0 + x1) / 2 + tx, (y0 + y1) / 2 + ty
        texts = [html.unescape(t).strip() for t in _TEXT.findall(body)]
        label = texts[0] if texts else (name.split(":")[-1] if ":" in name else name)
        group = name[len("persist "):-len(" to FalkorDB")] if (name.startswith("persist ") and name.endswith(" to FalkorDB")) else name.split(":")[0]
        node = {
            "id": name, "label": label, "group": group, "depth": name.count(":"),
            "x": round(cx, 1), "y": round(cy, 1),
            "w": round(x1 - x0, 1), "h": round(y1 - y0, 1),
            "pseudo": _is_pseudo(name),
        }
        nodes.append(node)
        pos[name] = node

    edges = []
    for t in _EDGE.findall(svg):
        e = html.unescape(t).strip()
        if "->" in e:
            a, b = e.split("->", 1)
            a, b = a.strip(), b.strip()
            if a in pos and b in pos:
                edges.append([a, b])
    return {"name": "dev-framework · flow", "nodes": nodes, "edges": edges}


async def fetch() -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=2.5) as c:
            r = await c.get(SVG_URL)
            r.raise_for_status()
        data = _parse(r.text)
        if data["nodes"]:
            _cache["data"] = data
        return data
    except Exception:
        return _cache["data"] or {"name": "pipeline", "nodes": [], "edges": []}
