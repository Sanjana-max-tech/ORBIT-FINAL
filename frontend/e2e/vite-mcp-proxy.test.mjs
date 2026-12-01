import assert from "node:assert/strict";
import http from "node:http";
import net from "node:net";
import { once } from "node:events";
import { spawn } from "node:child_process";
import { test } from "node:test";

async function freePort() {
  const server = net.createServer();
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const { port } = server.address();
  server.close();
  await once(server, "close");
  return port;
}

async function waitFor(url, process) {
  const deadline = Date.now() + 15_000;
  while (Date.now() < deadline) {
    if (process.exitCode !== null) throw new Error(`Vite exited with ${process.exitCode}`);
    try {
      const response = await fetch(url);
      if (response.ok) return response;
    } catch { /* Proxy is still starting. */ }
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  throw new Error("Vite proxy did not start in time");
}

test("development proxy injects its process-only MCP credential and strips browser headers", async () => {
  const upstreamPort = await freePort();
  const vitePort = await freePort();
  const upstream = http.createServer((request, response) => {
    response.setHeader("content-type", "application/json");
    response.end(JSON.stringify({ forwardedKey: request.headers["x-orbit-api-key"] ?? null }));
  });
  upstream.listen(upstreamPort, "127.0.0.1");
  await once(upstream, "listening");

  const vite = spawn(
    process.execPath,
    ["node_modules/vite/bin/vite.js", "--configLoader", "runner", "--host", "127.0.0.1", "--port", String(vitePort), "--strictPort"],
    {
      cwd: process.cwd(),
      windowsHide: true,
      stdio: "ignore",
      env: {
        ...process.env,
        ORBIT_API_TARGET: `http://127.0.0.1:${upstreamPort}`,
        ORBIT_DEV_API_KEY: "server-only-test-key",
      },
    },
  );

  try {
    const response = await waitFor(`http://127.0.0.1:${vitePort}/api/v1/projects/1/mcp-servers`, vite);
    const result = await response.json();
    assert.equal(result.forwardedKey, "server-only-test-key");

    const forged = await fetch(`http://127.0.0.1:${vitePort}/api/v1/projects/1/mcp-servers`, {
      headers: { "x-orbit-api-key": "browser-supplied-key" },
    });
    assert.equal((await forged.json()).forwardedKey, "server-only-test-key");
  } finally {
    upstream.close();
    await once(upstream, "close");
    if (vite.exitCode === null) {
      vite.kill();
      await Promise.race([once(vite, "exit"), new Promise((resolve) => setTimeout(resolve, 3_000))]);
    }
  }
});
