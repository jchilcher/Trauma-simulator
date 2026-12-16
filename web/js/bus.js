// Thin client over the simulation worker: typed pub/sub plus send(). Keeps app.js free of
// postMessage plumbing. One worker, module type, so it can `import` config and the vendored
// Pyodide runtime.

export class Bus {
  constructor(url) {
    this.worker = new Worker(url, { type: "module" });
    this.handlers = new Map();
    this.worker.onmessage = (ev) => {
      const m = ev.data || {};
      const hs = this.handlers.get(m.type);
      if (hs) for (const h of hs) h(m);
      const any = this.handlers.get("*");
      if (any) for (const h of any) h(m);
    };
    this.worker.onerror = (e) => {
      const hs = this.handlers.get("error");
      if (hs) for (const h of hs) h({ type: "error", where: "worker", message: e.message });
    };
  }
  on(type, fn) {
    if (!this.handlers.has(type)) this.handlers.set(type, []);
    this.handlers.get(type).push(fn);
    return this;
  }
  send(msg, transfer) { this.worker.postMessage(msg, transfer || []); }
}
