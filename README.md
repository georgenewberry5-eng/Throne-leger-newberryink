# Throne-leger-newberryink

The repository includes a dependency-free in-memory transaction ledger and
validation suite. Run it with Node.js:

```sh
node --test ledger.test.js
```

The ledger exposes `Blockchain`, `ApiGateway`, and `ScriptBytecodeEngine` from
`ledger.js`. Transactions are validated before entering the pending pool or
registry; commits produce hash-linked blocks, and empty commits are rejected.

The Python wire-verification utility remains separate and never submits a
payment.

Start the local HTTP server on port 3000 with:

```sh
PORT=3000 node server.js
```

It exposes `/health`, `/api/capabilities`, and `/api/export/books`, plus
`POST /api/transactions` and `POST /api/commit`. It binds to `127.0.0.1` by
default. The server is an in-memory desk ledger only; it does not hold private
keys, sign or broadcast Bitcoin transactions, or confirm bank finality.

The supplied shard-leaf payload and its payload hash can be checked with:

```sh
node --test shard_leaf.test.js
```

Run all JavaScript tests with:

```sh
npm test
```

### Deployment preparation

Deployment templates are provided for Render (`render.yaml`), Fly.io
(`fly.toml` and `Dockerfile`), and AWS App Runner
(`deploy/aws/apprunner.yaml`). They are prepared only; no cloud resources have
been created. AWS requires an App Runner GitHub connection, and Fly.io requires
a unique app name in `fly.toml`.

**These templates are not production-ready:** the transaction and books
endpoints do not require authentication, and ledger data exists only in
memory. Do not deploy them publicly with real or sensitive financial records.
Public cloud deployments may incur charges.
