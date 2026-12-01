import assert from "node:assert/strict";

export async function requireIsolatedBackend(origin, schema, apiKey) {
  assert.match(schema ?? "", /^orbit_(?:frontend_e2e|lifecycle_e2e)_[0-9a-f]{10,32}$/,
    "A disposable test schema from the lifecycle launcher is required");
  const url = new URL("/api/v1/health/", origin);
  assert.ok(url.protocol === "http:" && ["127.0.0.1", "localhost", "[::1]"].includes(url.hostname),
    "Live browser tests require a locally launched API");
  const reply = await fetch(url, {
    headers: apiKey ? { "x-orbit-api-key": apiKey } : {},
    signal: AbortSignal.timeout(5000),
  });
  assert.equal(reply.status, 200, "The isolated backend must be available");
  const health = await reply.json();
  assert.equal(health.test_schema, schema, "Backend connection must match the expected disposable schema");
}
