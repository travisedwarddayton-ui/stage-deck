/* stage-deck — SSE router. Forwards live graph events to the glass-tile renderer
   (graph.js / window.Deck). Telemetry channels (gpu/system/vllm) still arrive but
   are ignored here — those panels were dropped for the pipeline demo. */
(() => {
  const ROUTER = {
    topology: (e) => window.Deck && Deck.onTopology(e),
    node: (e) => window.Deck && Deck.onNode(e),
    done: (e) => window.Deck && Deck.onDone(e),
  };
  function connect() {
    const es = new EventSource("/events");
    es.onmessage = (m) => {
      let e; try { e = JSON.parse(m.data); } catch { return; }
      const fn = ROUTER[e.type]; if (fn) fn(e);
    };
    es.onerror = () => {}; // auto-reconnects
  }
  connect();
})();
