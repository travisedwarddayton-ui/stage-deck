# stage-deck

Live "AI command-center" overlay for the OBS virtual camera: an animated LangGraph
pipeline as the background + a blurred talking-head bubble, driven by a small
FastAPI/SSE service. Built to present/narrate a graph while it runs.

## What it does
- **Animated pipeline** (`web/`): renders the dev-framework graph as frosted glass
  tiles at graphviz's own layout (parsed from `deathstar:8090/detail.svg`) — clean
  hierarchy, no overlaps, children fan out. The active stage glows, particles flow,
  the camera glides to follow it. Loops as a playthrough (~2 min/stage; persist &
  upsert tick at 3 s) and snaps to **live** execution when real node events arrive.
- **Talking-head circle** (top-right): the camera shows through a transparent hole
  punched in the overlay, framed by a ring, with RVM background-removal (blur) — the
  circle-over-live-background trick, since OBS's mask filter crashes on this GPU.
- **Telemetry service** (`service/`): FastAPI on `:8009` — `/graph` (parsed topology
  + graphviz positions), `/events` (SSE), `/ingest` (graph emitter), `/metrics`
  (GPU/system via NVML). No-cache so OBS's CEF reloads assets.

## Run
    uv venv && uv pip install -e .         # fastapi uvicorn pynvml httpx
    .venv/bin/python -m uvicorn service.app:app --host 127.0.0.1 --port 8009
Managed in prod by `~/.config/systemd/user/stage-deck.service`. OBS points a Browser
Source at `http://localhost:8009/`.

## Drive it with a real graph
Wrap any LangGraph run (opt-in, falls back to plain invoke when `STAGE_DECK != 1`):

    from stage_emitter import run_with_deck            # async
    final = await run_with_deck(graph, state, name="my-pipeline")

`emitter/demo_pipeline.py` is a standalone example.

## Notes
- OBS Browser Source renders **software** here (CEF blocklists the NVIDIA 595 driver);
  fine for canvas/SVG. RVM matting runs on the GPU (CUDA).
- Layout/positions come from graphviz — change the graph in the source viewer and
  `/graph` re-parses it.
