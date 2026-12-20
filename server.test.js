"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");
const { createBlockoServer } = require("./server");

async function startTestServer(t) {
  const server = createBlockoServer();
  await new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", resolve);
  });
  t.after(() => new Promise((resolve) => server.close(resolve)));
  return `http://127.0.0.1:${server.address().port}`;
}

test("reports health and conservative settlement capabilities", async (t) => {
  const baseUrl = await startTestServer(t);

  const healthResponse = await fetch(`${baseUrl}/health`);
  assert.equal(healthResponse.status, 200);
  assert.deepEqual(await healthResponse.json(), { status: "healthy" });

  const capabilitiesResponse = await fetch(`${baseUrl}/api/capabilities`);
  assert.equal(capabilitiesResponse.status, 200);
  assert.deepEqual(await capabilitiesResponse.json(), {
    settlement_layer: "DESK_BOOKS_ONLY",
    bank_finality: "NOT_CONFIRMED",
    holds_private_keys: false,
    signing_enabled: false,
    broadcasting_enabled: false,
    production_fhe: false,
    spend: "CLIENT_WALLET_ONLY",
  });
});

test("accepts and commits transactions and exports the desk books", async (t) => {
  const baseUrl = await startTestServer(t);
  const payload = {
    id: "server-test-001",
    date: "2026-12-20",
    category: "Control",
    type: "income",
    description: "Server integration test",
    amount: 100,
    fee: 1,
  };

  const submitResponse = await fetch(`${baseUrl}/api/transactions`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ payload }),
  });
  assert.equal(submitResponse.status, 201);

  const commitResponse = await fetch(`${baseUrl}/api/commit`, {
    method: "POST",
  });
  assert.equal(commitResponse.status, 200);

  const exportResponse = await fetch(`${baseUrl}/api/export/books`);
  assert.equal(exportResponse.status, 200);
  assert.deepEqual(await exportResponse.json(), {
    settlement_layer: "DESK_BOOKS_ONLY",
    bank_finality: "NOT_CONFIRMED",
    entries: [payload],
  });
});

test("rejects malformed JSON and unknown routes", async (t) => {
  const baseUrl = await startTestServer(t);

  const malformedResponse = await fetch(`${baseUrl}/api/transactions`, {
    method: "POST",
    body: "{",
  });
  assert.equal(malformedResponse.status, 400);
  assert.deepEqual(await malformedResponse.json(), {
    error: "Request body must be valid JSON.",
  });

  const missingResponse = await fetch(`${baseUrl}/missing`);
  assert.equal(missingResponse.status, 404);
});
