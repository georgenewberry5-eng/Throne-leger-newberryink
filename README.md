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

The supplied shard-leaf payload hash and serialized leaf-record hash can be
checked with:

```sh
node --test shard_leaf.test.js
```
