// SPDX-License-Identifier: LicenseRef-ABPM
import assert from "node:assert/strict";
import { request as httpRequest, createServer } from "node:http";
import { test } from "node:test";
import { Cluster } from "./cluster.mjs";
import { createProxy } from "./proxy.mjs";

/** Atrapa procesu uvicorn: stan zdrowia i licznik pracy sterowane z testu. */
function fakeWorld() {
  const nodes = new Map();
  const events = [];
  const spawnNode = (name, port, role) => {
    let resolveExit;
    const exited = new Promise((r) => (resolveExit = r));
    const node = { name, port, role, healthy: false, active_runs: 0, engine_active: 0, killed: false, background: role === "primary" };
    nodes.set(port, node);
    events.push(`spawn ${name} ${role}`);
    setTimeout(() => (node.healthy = !node.failStart), 5);
    return {
      kill: () => {
        node.killed = true;
        events.push(`kill ${name}`);
        resolveExit(0);
      },
      exited,
    };
  };
  const health = async (port) => {
    const n = nodes.get(port);
    if (!n || n.killed || !n.healthy) return null;
    return { ok: true, active_runs: n.active_runs, engine_active: n.engine_active };
  };
  const control = async (port, action) => {
    const n = nodes.get(port);
    events.push(`${action} ${n.name}`);
    n.background = action === "promote";
    return true;
  };
  return { nodes, events, spawnNode, health, control };
}

const make = (w, extra = {}) =>
  new Cluster({ ...w, inflight: () => 0, sleep: (ms) => new Promise((r) => setTimeout(r, Math.min(ms, 5))), ports: [9101, 9102], pollMs: 1, ...extra });

test("start: pierwszy węzeł primary, ruch dopiero po /api/health", async () => {
  const w = fakeWorld();
  const c = make(w);
  assert.equal(c.target(), null);
  assert.equal(await c.start(), true);
  assert.equal(c.target(), 9101);
});

test("wymiana kodu: nowy węzeł przejmuje ruch po zdrowym health, stary ginie dopiero po dokończeniu pracy", async () => {
  const w = fakeWorld();
  const c = make(w);
  await c.start();
  w.nodes.get(9101).active_runs = 1; // agent pracuje na starym węźle
  const done = c.rollout();
  await new Promise((r) => setTimeout(r, 60));
  assert.equal(c.target(), 9102, "nowy ruch idzie już na nowy węzeł");
  assert.equal(w.nodes.get(9101).killed, false, "stary pracuje dalej — agent nie jest przerwany");
  assert.equal(w.nodes.get(9102).background, false, "nowy węzeł nie prowadzi pracy w tle, dopóki stary żyje");
  w.nodes.get(9101).active_runs = 0;
  assert.equal(await done, true);
  assert.equal(w.nodes.get(9101).killed, true);
  assert.equal(w.nodes.get(9102).background, true);
  assert.deepEqual(w.events.filter((e) => /promote|demote|kill/.test(e)), ["demote api-a", "kill api-a", "promote api-b"]);
});

test("nowy węzeł, który nie przechodzi health (błąd w kodzie): ruch zostaje na starym, nowy jest wyłączany", async () => {
  const w = fakeWorld();
  const c = make(w, { healthTimeoutMs: 80 });
  await c.start();
  const spawn = w.spawnNode;
  c.spawnNode = (name, port, role) => {
    const h = spawn(name, port, role);
    w.nodes.get(port).failStart = true;
    return h;
  };
  assert.equal(await c.rollout(), false);
  assert.equal(c.target(), 9101);
  assert.equal(w.nodes.get(9101).killed, false);
  assert.equal(w.nodes.get(9102).killed, true);
});

test("żądania w toku na starym węźle wstrzymują jego wyłączenie", async () => {
  const w = fakeWorld();
  let busy = 2;
  const c = make(w, { inflight: (p) => (p === 9101 ? busy : 0) });
  await c.start();
  const done = c.rollout();
  await new Promise((r) => setTimeout(r, 40));
  assert.equal(w.nodes.get(9101).killed, false);
  busy = 0;
  await done;
  assert.equal(w.nodes.get(9101).killed, true);
});

test("kolejne wymiany przełączają a↔b; równoległa wymiana jest odrzucana", async () => {
  const w = fakeWorld();
  const c = make(w);
  await c.start();
  const first = c.rollout();
  assert.equal(await c.rollout(), false, "druga wymiana w trakcie pierwszej");
  assert.equal(await first, true);
  assert.equal(c.target(), 9102);
  assert.equal(await c.rollout(), true);
  assert.equal(c.target(), 9101);
});

test("zatrzymanie obu węzłów: proxy odpowiada 503 z komunikatem, bez zawieszenia", async () => {
  const w = fakeWorld();
  const c = make(w);
  await c.start();
  const proxy = createProxy({ getTarget: c.target });
  await proxy.listen(0);
  const port = proxy.server.address().port;
  const get = () =>
    new Promise((resolve, reject) => {
      const req = httpRequest({ host: "127.0.0.1", port, path: "/api/health" }, (res) => {
        let body = "";
        res.on("data", (d) => (body += d));
        res.on("end", () => resolve({ status: res.statusCode, body }));
      });
      req.on("error", reject);
      req.end();
    });
  c.stopAll();
  await new Promise((r) => setTimeout(r, 10));
  const res = await get();
  assert.equal(res.status, 503);
  assert.equal(JSON.parse(res.body).error.code, "api_unavailable");
  await proxy.close();
});

test("proxy przekazuje ruch i liczy żądania w toku", async () => {
  let release;
  const gate = new Promise((r) => (release = r));
  const upstream = createServer(async (req, res) => {
    await gate;
    res.writeHead(200, { "Content-Type": "text/plain" });
    res.end("ok " + req.url);
  });
  await new Promise((r) => upstream.listen(0, "127.0.0.1", r));
  const upPort = upstream.address().port;
  const proxy = createProxy({ getTarget: () => upPort });
  await proxy.listen(0);
  const port = proxy.server.address().port;
  const pending = new Promise((resolve) => {
    httpRequest({ host: "127.0.0.1", port, path: "/x" }, (res) => {
      let body = "";
      res.on("data", (d) => (body += d));
      res.on("end", () => resolve(body));
    }).end();
  });
  await new Promise((r) => setTimeout(r, 30));
  assert.equal(proxy.inflight(upPort), 1);
  release();
  assert.equal(await pending, "ok /x");
  await new Promise((r) => setTimeout(r, 10));
  assert.equal(proxy.inflight(upPort), 0);
  await proxy.close();
  upstream.closeAllConnections?.();
  upstream.close();
});
