# PLaDe payment workflow simulator

This repository contains a local development simulator, not a bank or payment
processor integration. Submitting or settling a simulated payment never moves
money. The service binds to `127.0.0.1` and intentionally has no live-transfer
adapter or production migration command.

## Run locally

Use three different development-only token values:

```sh
export PLADE_MAKER_TOKEN='local-maker-token'
export PLADE_CHECKER1_TOKEN='local-checker-one-token'
export PLADE_CHECKER2_TOKEN='local-checker-two-token'
python3 payment_service.py
```

By default, the SQLite database is `plade_dev.db` and the API listens on port
8000. Set `PLADE_DB` or `PLADE_PORT` to change those local-development values.
Startup applies the versioned SQLite migration in `migrations/`.

Run the tests without installing dependencies:

```sh
python3 -m unittest -v
```

## Simulated payment flow

Create a request using a non-sensitive test beneficiary reference:

```sh
curl -X POST http://127.0.0.1:8000/payments \
  -H "Authorization: Bearer $PLADE_MAKER_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"amount":"12.34","currency":"USD","rail":"ACH","beneficiary_ref":"TEST-001","idempotency_key":"test-payment-001"}'
```

Use the returned `payment_id` for two approvals, one from each checker token:

```sh
curl -X POST "http://127.0.0.1:8000/payments/$PAYMENT_ID/approve" \
  -H "Authorization: Bearer $PLADE_CHECKER1_TOKEN"
curl -X POST "http://127.0.0.1:8000/payments/$PAYMENT_ID/approve" \
  -H "Authorization: Bearer $PLADE_CHECKER2_TOKEN"
```

Only after both approvals can a maker mark the payment as mock-submitted:

```sh
curl -X POST "http://127.0.0.1:8000/payments/$PAYMENT_ID/submit" \
  -H "Authorization: Bearer $PLADE_MAKER_TOKEN"
```

The optional `/mock-settle` endpoint creates balanced demonstration ledger
entries only. Responses explicitly report that live execution is false and no
money moved. The environment-token mapping is for local testing, not production
authentication.
