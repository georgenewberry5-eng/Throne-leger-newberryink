"use strict";

const http = require("node:http");
const { ApiGateway, Blockchain } = require("./ledger");

const MAX_BODY_BYTES = 1_048_576;
const SETTLEMENT_STATUS = Object.freeze({
  settlement_layer: "DESK_BOOKS_ONLY",
  bank_finality: "NOT_CONFIRMED",
});

function sendJson(response, statusCode, data) {
  response.writeHead(statusCode, {
    "content-type": "application/json; charset=utf-8",
    "cache-control": "no-store",
  });
  response.end(JSON.stringify(data));
}

async function readJson(request) {
  const chunks = [];
  let size = 0;

  for await (const chunk of request) {
    size += chunk.length;
    if (size > MAX_BODY_BYTES) {
      const error = new Error("Request body exceeds the 1 MiB limit.");
      error.statusCode = 413;
      throw error;
    }
    chunks.push(chunk);
  }

  try {
    return JSON.parse(Buffer.concat(chunks).toString("utf8"));
  } catch {
    const error = new Error("Request body must be valid JSON.");
    error.statusCode = 400;
    throw error;
  }
}

function createBlockoServer() {
  const blockchain = new Blockchain();
  const gateway = new ApiGateway(blockchain);

  return http.createServer(async (request, response) => {
    const url = new URL(request.url, "http://localhost");

    if (request.method === "GET" && url.pathname === "/health") {
      sendJson(response, 200, { status: "healthy" });
      return;
    }

    if (request.method === "GET" && url.pathname === "/api/capabilities") {
      sendJson(response, 200, {
        ...SETTLEMENT_STATUS,
        holds_private_keys: false,
        signing_enabled: false,
        broadcasting_enabled: false,
        production_fhe: false,
        spend: "CLIENT_WALLET_ONLY",
      });
      return;
    }

    if (request.method === "GET" && url.pathname === "/api/export/books") {
      sendJson(response, 200, {
        ...SETTLEMENT_STATUS,
        entries: gateway.entries,
      });
      return;
    }

    if (request.method === "POST" && url.pathname === "/api/transactions") {
      try {
        const result = await gateway.handlePostTransactionRoute({
          body: await readJson(request),
        });
        sendJson(response, result.statusCode, result.data);
      } catch (error) {
        if (error.statusCode === 400 || error.statusCode === 413) {
          sendJson(response, error.statusCode, { error: error.message });
          return;
        }
        console.error("BLOCKO transaction request failed:", error);
        sendJson(response, 500, { error: "Internal server error." });
      }
      return;
    }

    if (request.method === "POST" && url.pathname === "/api/commit") {
      const result = await gateway.handleCommitBlocksRoute();
      sendJson(response, result.statusCode, result.data);
      return;
    }

    sendJson(response, 404, { error: "Not found." });
  });
}

function startServer() {
  const port = Number(process.env.PORT ?? 3000);
  const host = process.env.HOST ?? "127.0.0.1";
  if (!Number.isInteger(port) || port < 0 || port > 65_535) {
    throw new RangeError("PORT must be an integer from 0 to 65535.");
  }

  const server = createBlockoServer();
  server.listen(port, host, () => {
    console.log(`BLOCKO desk server listening at http://${host}:${server.address().port}`);
  });
  return server;
}

if (require.main === module) {
  startServer();
}

module.exports = { createBlockoServer, startServer };
