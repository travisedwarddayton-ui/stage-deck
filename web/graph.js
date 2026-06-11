/* stage-deck — animated LangGraph renderer (glass tiles on graphviz's layout).
   Nodes are drawn at the EXACT positions graphviz computed (from /graph), so the
   parent/child structure, horizontal fan-out and spacing match the viewer — no
   re-simulation, no overlaps. We add: glass styling, an active-stage glow, edge
   particles, a camera that glides to the active node, a ≈2-min-per-stage
   playthrough (persist/upsert tick fast), and live takeover from SSE node events. */
window.Deck = (() => {
  let G = null, links = [], state = {}, meta = {}, order = [];
  let lastActive = null, activeLinks = new Set(), playIdx = 0, playTimer = null;
  let liveUntil = 0, startedAt = 0, lastGroup = null;

  const COL = { activeEdge: "rgba(57,208,255,.75)", idleEdge: "rgba(120,160,200,.16)", accent: "#39d0ff", good: "#46e0a0" };
  const ZOOM = 3.0;        // graphviz units -> readable on-screen tiles
  const BIAS_X = 230;      // keep the active node left-of-centre (room for the circle on the right)
  const STAGE_MS = 120000; // ≈2 min narration per new top-level stage
  const CHILD_MS = 5000;   // other child sub-stages
  const FS = 11;           // tile font (graph units); ZOOM makes it readable
  const $ = (id) => document.getElementById(id);
  const lid = (l) => (l.source.id || l.source) + "->" + (l.target.id || l.target);

  function topoOrder(nodes, edges) {
    const adj = {}, indeg = {};
    nodes.forEach((n) => { adj[n.id] = []; indeg[n.id] = 0; });
    edges.forEach(([a, b]) => { if (adj[a] && b in indeg) { adj[a].push(b); indeg[b]++; } });
    const q = nodes.filter((n) => !indeg[n.id]).map((n) => n.id);
    const ord = [], seen = new Set();
    while (q.length) { const x = q.shift(); if (seen.has(x)) continue; seen.add(x); ord.push(x); (adj[x] || []).forEach((y) => q.push(y)); }
    nodes.forEach((n) => { if (!seen.has(n.id)) ord.push(n.id); });
    return ord;
  }

  function render(data) {
    const nodes = (data.nodes || []).map((n) => ({ ...n, fx: n.x, fy: n.y })); // pin to graphviz layout
    links = (data.edges || []).map(([s, t]) => ({ source: s, target: t }));
    meta = {}; state = {}; nodes.forEach((n) => { meta[n.id] = n; state[n.id] = n.pseudo ? "pseudo" : "pending"; });
    order = topoOrder(nodes, data.edges || []).filter((id) => meta[id] && !meta[id].pseudo);
    lastActive = null; activeLinks = new Set(); playIdx = 0; lastGroup = null;

    const el = $("graph"); el.innerHTML = "";
    G = ForceGraph()(el)
      .backgroundColor("rgba(0,0,0,0)")
      .width(window.innerWidth).height(window.innerHeight)
      .graphData({ nodes, links })
      .cooldownTicks(0)              // positions are fixed; no physics
      .nodeRelSize(1)
      .linkColor((l) => (activeLinks.has(lid(l)) ? COL.activeEdge : COL.idleEdge))
      .linkWidth((l) => (activeLinks.has(lid(l)) ? 2.5 : 1))
      .linkDirectionalParticles((l) => (activeLinks.has(lid(l)) ? 4 : 0))
      .linkDirectionalParticleWidth(3.2).linkDirectionalParticleSpeed(0.014).linkDirectionalParticleColor(() => COL.accent)
      .nodeCanvasObject(drawTile).nodePointerAreaPaint(() => {})
      .enableZoomInteraction(false).enablePanInteraction(false).enableNodeDrag(false);

    const place = () => { G.zoom(ZOOM, 0); const f = meta[order[0]]; if (f) G.centerAt(f.x + BIAS_X, f.y, 0); };
    setTimeout(place, 60); G.onEngineStop(place);

    const t = $("graph-title"); if (t) { t.textContent = data.name || ""; t.classList.toggle("hidden", !data.name); }
    startPlaythrough();
  }

  function roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath(); ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath();
  }

  function drawTile(node, ctx) {
    if (!Number.isFinite(node.x) || !Number.isFinite(node.y)) return;
    if (node.pseudo) { ctx.beginPath(); ctx.arc(node.x, node.y, 2.4, 0, 2 * Math.PI); ctx.fillStyle = "rgba(150,180,210,.3)"; ctx.fill(); return; }
    const st = state[node.id] || "pending";
    const label = (node.label || node.id || "").replace(/_/g, " ");
    ctx.font = `600 ${FS}px Inter, system-ui, sans-serif`;
    const tw = ctx.measureText(label).width;
    const pulse = st === "active" ? 1 + 0.04 * Math.sin(Date.now() / 200) : 1;
    const w = Math.max(node.w || 60, tw + 14) * pulse, h = Math.max(node.h || 28, FS + 12) * pulse;
    const x = node.x - w / 2, y = node.y - h / 2, r = 7;
    roundRect(ctx, x, y, w, h, r);
    if (st === "active") { ctx.shadowColor = COL.accent; ctx.shadowBlur = 22; }
    else if (st === "done") { ctx.shadowColor = COL.good; ctx.shadowBlur = 5; }
    else ctx.shadowBlur = 0;
    const g = ctx.createLinearGradient(x, y, x, y + h);
    if (st === "active") { g.addColorStop(0, "rgba(40,72,98,.95)"); g.addColorStop(1, "rgba(20,34,48,.95)"); }
    else if (st === "done") { g.addColorStop(0, "rgba(22,46,40,.85)"); g.addColorStop(1, "rgba(14,28,26,.85)"); }
    else { g.addColorStop(0, "rgba(20,28,38,.66)"); g.addColorStop(1, "rgba(12,18,26,.66)"); }
    ctx.fillStyle = g; ctx.fill(); ctx.shadowBlur = 0;
    ctx.lineWidth = st === "active" ? 1.4 : 0.6;
    ctx.strokeStyle = st === "active" ? COL.accent : st === "done" ? "rgba(70,224,160,.7)" : "rgba(150,180,210,.26)";
    ctx.stroke();
    ctx.font = `600 ${FS}px Inter, system-ui, sans-serif`;
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillStyle = st === "pending" ? "rgba(200,214,230,.62)" : "#eef4fb";
    ctx.fillText(label, node.x, node.y);
  }

  function activate(id, { live } = {}) {
    if (!G || !(id in state) || meta[id]?.pseudo) return;
    if (lastActive && lastActive !== id) state[lastActive] = "done";
    state[id] = "active"; lastActive = id; startedAt = performance.now();
    activeLinks = new Set(links.filter((l) => (l.target.id || l.target) === id).map(lid));
    G.graphData(G.graphData());
    links.filter((l) => (l.target.id || l.target) === id).forEach((l) => { try { G.emitParticle(l); } catch (_) {} });
    const n = meta[id];
    if (n && Number.isFinite(n.x)) G.centerAt(n.x + BIAS_X, n.y, 900);
    if (live) liveUntil = Date.now() + 10000;
  }

  function startPlaythrough() {
    if (playTimer) clearTimeout(playTimer);
    const step = () => {
      if (Date.now() < liveUntil) { playTimer = setTimeout(step, 1500); return; }
      if (!order.length) { playTimer = setTimeout(step, 1500); return; }
      if (playIdx >= order.length) { playIdx = 0; Object.keys(state).forEach((k) => { if (state[k] !== "pseudo") state[k] = "pending"; }); lastActive = null; lastGroup = null; }
      const id = order[playIdx++];
      activate(id);
      const m = meta[id] || {};
      const lbl = (m.label || id).toLowerCase();
      const isNewStage = m.group && m.group !== lastGroup;
      lastGroup = m.group;
      let delay;
      if (lbl.includes("persist") || lbl.includes("upsert")) delay = 3000;
      else if (playIdx <= 1) delay = 3500;
      else if (isNewStage) delay = STAGE_MS;
      else delay = CHILD_MS;
      playTimer = setTimeout(step, delay);
    };
    playTimer = setTimeout(step, 700);
  }

  function onTopology(e) { render(e); }
  function onNode(e) { activate(e.node, { live: true }); }
  function onDone() { if (lastActive) state[lastActive] = "done"; activeLinks = new Set(); if (G) G.graphData(G.graphData()); }

  window.addEventListener("resize", () => { if (G) G.width(window.innerWidth).height(window.innerHeight); });
  fetch("/graph").then((r) => r.json()).then(render)
    .catch((e) => { try { fetch("/clientlog", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ msg: "graph load FAILED: " + (e && e.stack || e) }) }); } catch (_) {} });
  return { onTopology, onNode, onDone };
})();
