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

`zerohash_payouts.py` prepares three fixed-amount payout requests and supports
sequential submission only after every request passes provider preflight. It
requires both an explicit approval argument and `BLOCKO_ONEPAY_LIVE_ENABLED=true`;
the live flag is intentionally not enabled by default. A plan hash detects
accidental or post-review changes, but is not a digital signature or proof of
approval. Submission is not atomic; reconcile provider state before retrying
after a partial failure. Tests use a mock client and never contact Zero Hash:

```sh
python -m unittest -v test_zerohash_payouts.py
```

The supplied shard-leaf payload hash and serialized leaf-record hash can be
checked with:

```sh
node --test shard_leaf.test.js
```
