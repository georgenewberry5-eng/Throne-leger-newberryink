"""Prepare and, when explicitly enabled, submit Zero Hash payout batches."""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import time
from dataclasses import asdict, dataclass
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

VERSION = "2.0"
COUNT = 3
AMOUNT = "100000.00"
TOTAL_AMOUNT = "300000.00"
ROUTE = "/payouts"


class ProviderError(RuntimeError):
    pass


class PartialBatchError(ProviderError):
    def __init__(self, message, accepted):
        super().__init__(message)
        self.accepted = accepted


@dataclass(frozen=True)
class Config:
    environment: str
    payor_code: str
    beneficiary_code: str
    external_account_id: str
    originator_code: str = ""
    asset: str = "USDC"
    account_model: str = "omnibus"

    def __post_init__(self):
        if self.environment not in ("cert", "prod"):
            raise ValueError("environment must be cert or prod")
        if self.account_model not in ("omnibus", "fully_disclosed"):
            raise ValueError("Invalid account model")
        if not all((
            self.payor_code.strip(),
            self.beneficiary_code.strip(),
            self.external_account_id.strip(),
            self.asset.strip(),
        )):
            raise ValueError("Payout configuration values must not be empty")

    @property
    def base_url(self):
        if self.environment == "prod":
            return "https://api.zerohash.com"
        return "https://api.cert.zerohash.com"

    @classmethod
    def from_env(cls):
        env = os.getenv("ZEROHASH_ENV", "cert").lower()
        names = {
            "payor_code": "ZEROHASH_PAYOR_PARTICIPANT_CODE",
            "beneficiary_code": "ZEROHASH_BENEFICIARY_PARTICIPANT_CODE",
            "external_account_id": "ZEROHASH_EXTERNAL_ACCOUNT_ID",
        }
        values = {}
        for field, env_name in names.items():
            value = os.getenv(env_name, "").strip()
            if not value:
                raise ValueError(f"Missing {env_name}")
            values[field] = value

        return cls(
            environment=env,
            originator_code=os.getenv(
                "ZEROHASH_ORIGINATOR_PARTICIPANT_CODE", ""
            ).strip(),
            asset=os.getenv("ZEROHASH_PAYOUT_ASSET", "USDC").strip().upper(),
            account_model=os.getenv("ZEROHASH_ACCOUNT_MODEL", "omnibus"),
            **values,
        )


@dataclass(frozen=True)
class Transfer:
    transfer_id: str
    idempotency_key: str
    amount: str
    asset: str
    payor_code: str
    originator_code: str
    beneficiary_code: str
    external_account_id: str
    account_model: str


@dataclass(frozen=True)
class BatchPlan:
    batch_id: str
    status: str
    total_amount: str
    transfers: tuple
    checks: dict
    plan_sha256: str


def canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def _idempotency_key(transfer_id, config):
    seed = canonical({
        "version": VERSION,
        "transfer_id": transfer_id,
        "amount": AMOUNT,
        "asset": config.asset,
        "payor_code": config.payor_code,
        "originator_code": config.originator_code,
        "beneficiary_code": config.beneficiary_code,
        "external_account_id": config.external_account_id,
        "account_model": config.account_model,
    })
    return hashlib.sha256(seed.encode()).hexdigest()


def _plan_body(batch_id, status, total_amount, checks, transfers):
    return {
        "version": VERSION,
        "batch_id": batch_id,
        "status": status,
        "total_amount": total_amount,
        "checks": checks,
        "transfers": [asdict(transfer) for transfer in transfers],
    }


def _plan_digest(batch_id, status, total_amount, checks, transfers):
    return hashlib.sha256(canonical(_plan_body(
        batch_id, status, total_amount, checks, transfers
    )).encode()).hexdigest()


def prepare_batch(batch_id, explicit_approval, config=None):
    if not isinstance(batch_id, str) or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", batch_id
    ):
        raise ValueError("Invalid batch ID")

    config = config or Config.from_env()
    checks = {
        "explicit_approval": explicit_approval is True,
        "payor_code_configured": bool(config.payor_code),
        "beneficiary_code_configured": bool(config.beneficiary_code),
        "external_account_configured": bool(config.external_account_id),
        "account_model_valid": config.account_model in (
            "omnibus", "fully_disclosed"
        ),
    }
    status = "READY_FOR_REVIEW" if all(checks.values()) else "BLOCKED"

    transfers = tuple(
        Transfer(
            transfer_id=f"{batch_id}-{number:02d}",
            idempotency_key=_idempotency_key(
                f"{batch_id}-{number:02d}", config
            ),
            amount=AMOUNT,
            asset=config.asset,
            payor_code=config.payor_code,
            originator_code=config.originator_code,
            beneficiary_code=config.beneficiary_code,
            external_account_id=config.external_account_id,
            account_model=config.account_model,
        )
        for number in range(1, COUNT + 1)
    )

    digest = _plan_digest(
        batch_id, status, TOTAL_AMOUNT, checks, transfers
    )
    return BatchPlan(
        batch_id=batch_id,
        status=status,
        total_amount=TOTAL_AMOUNT,
        transfers=transfers,
        checks=checks,
        plan_sha256=digest,
    )


def make_payload(transfer, validate):
    payor = {"participant_code": transfer.payor_code}
    if transfer.originator_code:
        payor["payor"] = {"participant_code": transfer.originator_code}

    return {
        "payor": payor,
        "beneficiary": {
            "participant_code": transfer.beneficiary_code,
            "external_account": {
                "external_account_id": transfer.external_account_id
            },
        },
        "payment": {
            "asset": transfer.asset,
            "quoted_asset": "USD",
            "total": transfer.amount,
            "description": f"BLOCKO payout {transfer.transfer_id}",
        },
        "account_model": transfer.account_model,
        "validate": validate,
        "metadata": {
            "client_ref": transfer.transfer_id,
            "batch_ref": "BLOCKO-ONEPAY",
        },
    }


class ZeroHashClient:
    def __init__(self, config=None):
        self.config = config or Config.from_env()
        self.api_key = os.getenv("ZEROHASH_API_PUBLIC_KEY", "")
        self.passphrase = os.getenv("ZEROHASH_API_PASSPHRASE", "")
        private_b64 = os.getenv("ZEROHASH_API_PRIVATE_KEY_B64", "")
        if not all((self.api_key, self.passphrase, private_b64)):
            raise ValueError("Missing Zero Hash API credentials")
        try:
            self.private_key = base64.b64decode(private_b64, validate=True)
        except (ValueError, base64.binascii.Error) as exc:
            raise ValueError("Invalid ZEROHASH_API_PRIVATE_KEY_B64") from exc
        if not self.private_key:
            raise ValueError("ZEROHASH_API_PRIVATE_KEY_B64 must not be empty")

    def post(self, payload, idempotency_key=None):
        body = canonical(payload)
        timestamp = str(int(time.time()))
        message = (timestamp + "POST" + ROUTE + body).encode()
        signature = base64.b64encode(
            hmac.new(self.private_key, message, hashlib.sha256).digest()
        ).decode()
        headers = {
            "Content-Type": "application/json",
            "X-SCX-API-KEY": self.api_key,
            "X-SCX-PASSPHRASE": self.passphrase,
            "X-SCX-TIMESTAMP": timestamp,
            "X-SCX-SIGNED": signature,
        }
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key

        request = Request(
            self.config.base_url + ROUTE,
            data=body.encode(),
            headers=headers,
            method="POST",
        )
        try:
            with urlopen(request, timeout=20) as response:
                status = response.status
                raw = response.read().decode()
        except HTTPError as exc:
            detail = exc.read().decode(errors="replace")
            raise ProviderError(
                f"Zero Hash HTTP {exc.code}: {detail}"
            ) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise ProviderError(str(exc)) from exc

        try:
            result = json.loads(raw) if raw else {}
        except json.JSONDecodeError as exc:
            raise ProviderError("Invalid JSON in Zero Hash response") from exc
        if not isinstance(result, dict):
            raise ProviderError("Unexpected provider response")
        return status, result

    def validate(self, transfer):
        status, result = self.post(make_payload(transfer, validate=True))
        if status != 200:
            raise ProviderError(f"Preflight rejected: HTTP {status}: {result}")
        return {"transfer_id": transfer.transfer_id, "validated": True}

    def submit(self, transfer):
        status, result = self.post(
            make_payload(transfer, validate=False),
            transfer.idempotency_key,
        )
        if status != 202:
            raise ProviderError(
                f"Expected HTTP 202; received {status}: {result}"
            )
        payout_id = result.get("payout_id")
        if not isinstance(payout_id, str) or not payout_id.strip():
            raise ProviderError("Missing provider payout ID")
        return {
            "transfer_id": transfer.transfer_id,
            "payout_id": payout_id,
            "status": result.get("status", "unknown"),
        }


def _validate_plan_for_submission(plan, config):
    if not isinstance(plan.plan_sha256, str) or not re.fullmatch(
        r"[0-9a-f]{64}", plan.plan_sha256
    ):
        raise ValueError("Invalid batch plan digest")
    expected_digest = _plan_digest(
        plan.batch_id,
        plan.status,
        plan.total_amount,
        plan.checks,
        plan.transfers,
    )
    if not hmac.compare_digest(plan.plan_sha256, expected_digest):
        raise ValueError("Batch plan integrity check failed")

    expected_checks = {
        "explicit_approval",
        "payor_code_configured",
        "beneficiary_code_configured",
        "external_account_configured",
        "account_model_valid",
    }
    if set(plan.checks) != expected_checks or any(
        value is not True for value in plan.checks.values()
    ):
        raise PermissionError("Batch plan is blocked or lacks approval")
    if plan.status != "READY_FOR_REVIEW":
        raise PermissionError("Batch plan is blocked or lacks approval")
    if len(plan.transfers) != COUNT:
        raise ValueError("Exactly three transfers required")
    if plan.total_amount != TOTAL_AMOUNT:
        raise ValueError("Unexpected batch total")

    for number, transfer in enumerate(plan.transfers, start=1):
        expected_id = f"{plan.batch_id}-{number:02d}"
        if transfer.transfer_id != expected_id:
            raise ValueError("Unexpected transfer ID in batch plan")
        if transfer.amount != AMOUNT:
            raise ValueError("Unexpected transfer amount in batch plan")
        if (
            transfer.asset != config.asset
            or transfer.payor_code != config.payor_code
            or transfer.originator_code != config.originator_code
            or transfer.beneficiary_code != config.beneficiary_code
            or transfer.external_account_id != config.external_account_id
            or transfer.account_model != config.account_model
        ):
            raise ValueError("Batch plan does not match client configuration")
        if transfer.idempotency_key != _idempotency_key(expected_id, config):
            raise ValueError("Invalid idempotency key in batch plan")


def submit_batch(plan, client, explicit_approval):
    if explicit_approval is not True:
        raise PermissionError("Explicit approval required")
    if os.getenv("BLOCKO_ONEPAY_LIVE_ENABLED", "").lower() != "true":
        raise PermissionError("Live submission is not enabled")
    if client.config.environment != "prod":
        raise PermissionError(
            "Live submission requires ZEROHASH_ENV=prod"
        )

    _validate_plan_for_submission(plan, client.config)

    validations = [
        client.validate(transfer)
        for transfer in plan.transfers
    ]

    accepted = []
    for transfer in plan.transfers:
        try:
            accepted.append(client.submit(transfer))
        except Exception as exc:
            raise PartialBatchError(
                f"Stopped after {len(accepted)} accepted payout(s). "
                "Reconcile provider state before retrying. "
                f"Error: {exc}",
                accepted,
            ) from exc

    return {
        "batch_id": plan.batch_id,
        "validated_count": len(validations),
        "accepted_count": len(accepted),
        "accepted": accepted,
        "settled": False,
    }


def _build_parser():
    parser = argparse.ArgumentParser(
        description="Prepare or submit a Zero Hash payout batch"
    )
    subcommands = parser.add_subparsers(dest="command", required=True)

    prepare = subcommands.add_parser("prepare", help="Prepare a review-only plan")
    prepare.add_argument("batch_id")

    submit = subcommands.add_parser("submit", help="Submit a live production batch")
    submit.add_argument("batch_id")
    submit.add_argument(
        "--approve-live-batch",
        required=True,
        metavar="BATCH_ID",
        help="Exact approval and batch ID, for example BLOCKO-300K-001",
    )
    return parser


def main(argv=None):
    args = _build_parser().parse_args(argv)

    if args.command == "prepare":
        plan = prepare_batch(args.batch_id, False)
        print(json.dumps(asdict(plan), indent=2))
        return 0

    if args.approve_live_batch != args.batch_id:
        raise PermissionError(
            "Approval batch ID must exactly match the submission batch ID"
        )

    client = ZeroHashClient()
    plan = prepare_batch(args.batch_id, True, client.config)
    result = submit_batch(plan, client, True)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
