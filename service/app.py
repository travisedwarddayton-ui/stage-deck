"""stage-deck — FastAPI + SSE telemetry/event service for the OBS live overlay.

Endpoints:
  GET  /metrics   one-shot JSON snapshot (gpu/system/vllm)
  GET  /events    SSE stream (gpu/system/vllm ticks + graph topology/node/done)
  POST /ingest    graph emitter posts {type: topology|node|done, ...}
  GET  /          static overlay (web/)

Run: uvicorn service.app:app --host 127.0.0.1 --port 8009
"""
from __future__ import annotations

import asyncio
import contextlib
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import gpu, graphsrc, system, vllm
from .bus import bus

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


async def _poll_gpu():
    while True:
        bus.publish(gpu.sample())
        await asyncio.sleep(0.33)  # ~3 Hz


async def _poll_system():
    while True:
        bus.publish(system.sample())
        await asyncio.sleep(1.0)


async def _poll_vllm():
    while True:
        bus.publish(await vllm.sample())
        await asyncio.sleep(2.0)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    tasks = [
        asyncio.create_task(_poll_gpu()),
        asyncio.create_task(_poll_system()),
        asyncio.create_task(_poll_vllm()),
    ]
    try:
        yield
    finally:
        for t in tasks:
            t.cancel()
        with contextlib.suppress(Exception):
            await asyncio.gather(*tasks, return_exceptions=True)


app = FastAPI(title="stage-deck", lifespan=lifespan)


@app.middleware("http")
async def no_cache(request: Request, call_next):
    resp = await call_next(request)
    # OBS's CEF aggressively caches; force fresh overlay assets every load
    resp.headers["Cache-Control"] = "no-store, max-age=0"
    return resp


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/metrics")
def metrics():
    return JSONResponse(
        {"gpu": gpu.sample(), "system": system.sample()}
    )


@app.get("/graph")
async def graph():
    """The user's real pipeline (parsed live from their viewer's overview.svg)."""
    return JSONResponse(await graphsrc.fetch())


@app.post("/clientlog")
async def clientlog(request: Request):
    try:
        body = await request.json()
        print("[overlay]", body.get("msg", body), flush=True)
    except Exception:
        pass
    return {"ok": True}


@app.post("/ingest")
async def ingest(request: Request):
    event = await request.json()
    if isinstance(event, dict) and "type" in event:
        bus.publish(event)
        return {"ok": True}
    return JSONResponse({"ok": False, "error": "need {type: ...}"}, status_code=400)


@app.get("/events")
async def events(request: Request):
    q = bus.subscribe()

    async def gen():
        # replay latest gpu/system/vllm so the overlay paints instantly
        for ev in bus.snapshot():
            yield bus.sse(ev)
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    ev = await asyncio.wait_for(q.get(), timeout=15)
                    yield bus.sse(ev)
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            bus.unsubscribe(q)

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# static overlay last so it doesn't shadow the API routes
if WEB_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host="127.0.0.1",
        port=int(os.environ.get("STAGE_DECK_PORT", "8009")),
        log_level="info",
    )
