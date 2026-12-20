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
node --test *.test.js
```
