#!/usr/bin/env node
// Zero-dependency production server for the Agent Autoloop board.
// Serves ./index.html and reverse-proxies /v1/* and /healthz to your local hub (no CORS issues).
//
// Usage:
//   node board/server.mjs
//   HUB_URL=http://127.0.0.1:8787 PORT=4173 node board/server.mjs

import { createServer } from "node:http";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const PORT = Number(process.env.PORT || 4173);
const HUB_URL = (process.env.HUB_URL || "http://127.0.0.1:8787").replace(/\/+$/, "");
const html = readFileSync(join(here, "index.html"));

const isProxyPath = (path) => path === "/healthz" || path.startsWith("/v1/");

const server = createServer(async (req, res) => {
  const url = new URL(req.url || "/", `http://${req.headers.host || "localhost"}`);

  if (url.pathname === "/" || url.pathname === "/index.html") {
    res.writeHead(200, { "content-type": "text/html; charset=utf-8", "cache-control": "no-cache" });
    res.end(html);
    return;
  }

  if (isProxyPath(url.pathname)) {
    const target = `${HUB_URL}${url.pathname}${url.search}`;
    const headers = {};
    if (req.headers.authorization) headers.authorization = req.headers.authorization;
    if (req.headers["content-type"]) headers["content-type"] = req.headers["content-type"];
    if (req.headers["last-event-id"]) headers["last-event-id"] = req.headers["last-event-id"];

    const controller = new AbortController();
    req.on("close", () => controller.abort());

    try {
      const hasBody = !["GET", "HEAD"].includes(req.method || "GET");
      const upstream = await fetch(target, {
        method: req.method,
        headers,
        body: hasBody ? req : undefined,
        duplex: hasBody ? "half" : undefined,
        signal: controller.signal,
      });

      const respHeaders = { "cache-control": "no-store" };
      const ct = upstream.headers.get("content-type");
      if (ct) respHeaders["content-type"] = ct;
      res.writeHead(upstream.status, respHeaders);

      if (!upstream.body) {
        res.end();
        return;
      }
      const reader = upstream.body.getReader();
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        res.write(value);
      }
      res.end();
    } catch (err) {
      if (controller.signal.aborted) return;
      res.writeHead(502, { "content-type": "application/json; charset=utf-8" });
      res.end(JSON.stringify({ error: `无法连接中台 ${HUB_URL}: ${err.message}` }));
    }
    return;
  }

  res.writeHead(404, { "content-type": "text/plain; charset=utf-8" });
  res.end("Not Found");
});

server.listen(PORT, "127.0.0.1", () => {
  console.log(`Agent Autoloop Board ready at http://127.0.0.1:${PORT}`);
  console.log(`Proxying /v1/* and /healthz -> ${HUB_URL}`);
});
