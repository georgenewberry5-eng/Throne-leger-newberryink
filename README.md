# Throne-leger-newberryink

The repository includes a dependency-free in-memory transaction ledger and
validation suite. Run it with Node.js:

```sh
node --test ledger.test.js
```

The ledger exposes `Blockchain`, `ApiGateway`, and `ScriptBytecodeEngine` from
`ledger.js`. Transactions are validated before entering the pending pool or
registry; commits produce hash-linked blocks, and empty commits are rejected.

The Python wire and webhook verification utilities are separate from payout
code and never submit payments. `zerohash_verify.py` validates the exact raw
request body plus the millisecond timestamp, using RSA-SHA256 when configured
and HMAC-SHA256 as the fallback. Install its RSA dependency and run its tests
with:

```sh
python -m pip install -r requirements.txt
python -m unittest -v test_zerohash_verify.py
```

Webhook signature verification does not provide notification idempotency;
applications must persist processed notification IDs separately.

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

For a live production batch, configure the provider values and credentials in
the process environment, set `ZEROHASH_ENV=prod` and
`BLOCKO_ONEPAY_LIVE_ENABLED=true`, then run:

```sh
python zerohash_payouts.py submit BLOCKO-300K-001 \
  --approve-live-batch BLOCKO-300K-001
```

The live command creates exactly three $100,000.00 tranches and refuses to run
unless the approval batch ID exactly matches the submitted batch ID. Keep
credentials out of source control and reconcile every partial provider
response before retrying.

For the `production` GitHub Actions environment, configure these environment
secrets. Repository secrets are not used unless their names are also
configured in the `production` environment:

- `ZEROHASH_API_PUBLIC_KEY`
- `ZEROHASH_API_PASSPHRASE`
- `ZEROHASH_API_PRIVATE_KEY_B64`
- `ZEROHASH_PAYOR_PARTICIPANT_CODE`
- `ZEROHASH_BENEFICIARY_PARTICIPANT_CODE`
- `ZEROHASH_EXTERNAL_ACCOUNT_ID`

Set each secret in the environment with:

```sh
gh secret set ZEROHASH_API_PUBLIC_KEY --env production
gh secret set ZEROHASH_API_PASSPHRASE --env production
gh secret set ZEROHASH_API_PRIVATE_KEY_B64 --env production
gh secret set ZEROHASH_PAYOR_PARTICIPANT_CODE --env production
gh secret set ZEROHASH_BENEFICIARY_PARTICIPANT_CODE --env production
gh secret set ZEROHASH_EXTERNAL_ACCOUNT_ID --env production
```

`ZEROHASH_ORIGINATOR_PARTICIPANT_CODE` is optional unless the originator
participant code is required for the payout account configuration.

The supplied shard-leaf payload hash and serialized leaf-record hash can be
checked with:

```sh
node --test shard_leaf.test.js
```

`verification/BLOCKO_GENESIS_WALLET_V002.json` is an additive structural
evidence register that preserves V001. Its exact P01 payload digest is
recomputed by the V002 tests; full Merkle-root verification remains pending
until complete shard hashes, pool payloads, and construction rules are
available. The declared proof checks are requirements, not claims that those
checks have passed. Supplied per-pool hash prefixes are recorded as truncated
evidence labels and are not treated as complete digests.

The V002 creator attribution lists George Anthony Newberry and the alias
"Satoshi" as user-provided and unverified; it is not an independently verified
identity claim.
