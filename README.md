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

The BLOCKO-to-OnePay batch planner prepares a deterministic, dry-run-only plan
for three $100,000 USD transfers. It validates the ABA routing checksum and
requires exact bank evidence plus explicit approval before marking a plan
`READY_FOR_REVIEW`. No live submission path is available.

Configure `BLOCKO_ONEPAY_ROUTING_NUMBER`, `BLOCKO_ONEPAY_ACCOUNT_NUMBER`,
`BLOCKO_ONEPAY_BENEFICIARY_NAME`, `BLOCKO_ONEPAY_RECEIVING_BANK`, and
`BLOCKO_ONEPAY_IDEMPOTENCY_KEY_SECRET` from a deployment secret manager. The
secret must be at least 32 bytes and remain stable across retries. Optionally
set `BLOCKO_BANK_EVIDENCE_PATH` to a JSON object containing `verified: true`,
`beneficiary_name`, `receiving_bank`, `routing_number`, and `account_number`.
Set `BLOCKO_EXPLICIT_APPROVAL=true` and optionally `BLOCKO_BATCH_ID` to produce
a ready-for-review plan; otherwise the plan is blocked. Run the planner with:

```sh
python3 blocko_onepay_batch.py
python3 -m unittest test_blocko_onepay_batch.py
```

`submit_batch` always raises `LIVE_SUBMISSION_DISABLED`. Connecting a signer or
settlement provider requires a separately reviewed implementation and is not
enabled by configuration.

The supplied shard-leaf payload hash and serialized leaf-record hash can be
checked with:

```sh
node --test shard_leaf.test.js
```
