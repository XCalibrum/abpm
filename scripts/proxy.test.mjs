// SPDX-License-Identifier: LicenseRef-ABPM
// Proxy trybu dwuwęzłowego: strumień przerwany przez węzeł zrywa też połączenie klienta.
import { test } from "node:test";
import assert from "node:assert/strict";
import { createServer, get } from "node:http";
import { createProxy } from "./proxy.mjs";

const listen = (server) => new Promise((resolve) => server.listen(0, "127.0.0.1", () => resolve(server.address().port)));

test("węzeł padł w trakcie strumienia: klient dostaje zerwanie zamiast wiecznego czekania", async () => {
  const sockets = new Set();
  const node = createServer((_req, res) => {
    res.writeHead(200, { "Content-Type": "text/event-stream" });
    res.write("data: {}\n\n");
  });
  node.on("connection", (s) => sockets.add(s));
  const nodePort = await listen(node);
  const proxy = createProxy({ getTarget: () => nodePort });
  const proxyPort = await listen(proxy.server);

  const ended = await new Promise((resolve) => {
    get({ host: "127.0.0.1", port: proxyPort, path: "/api/live/stream" }, (res) => {
      res.once("data", () => {
        for (const s of sockets) s.destroy(); // nagła śmierć węzła, bez końca odpowiedzi
      });
      res.on("error", () => resolve("error"));
      res.on("close", () => resolve("close"));
    });
  });
  assert.ok(["error", "close"].includes(ended));
  assert.equal(proxy.inflight(nodePort), 0);
  await proxy.close();
  node.close();
});
