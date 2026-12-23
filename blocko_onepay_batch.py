"""Versioned BLOCKO -> OnePay batch planner.

Prepares three USD transfers of $100,000 each. This module never signs,
broadcasts, or submits payments; a real authorized signer and settlement
provider adapter are not connected.

``plan_sha256`` detects accidental mutation; it is not an authenticity proof.
The idempotency key secret must be managed as a deployment secret and kept
stable for retries of the same batch.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import Decimal
import hashlib
import hmac
import json
import os
import re
from typing import Any

PLAN_VERSION = "1.0"
BATCH_COUNT = 3
TRANSFER_AMOUNT = Decimal("100000.00")
CURRENCY = "USD"
SOURCE = "BLOCKO"
DESTINATION = "ONEPAY"
BENEFICIARY = "George Newberry"
RECEIVING_BANK = "Coastal Community Bank"

_ROUTING_RE = re.compile(r"[0-9]{9}")
_ACCOUNT_RE = re.compile(r"[0-9]{4,17}")
_BATCH_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")


@dataclass(frozen=True)
class Transfer:
    transfer_id: str
    idempotency_key: str
    amount: str
    currency: str
    source: str
    destination: str
    beneficiary: str
    receiving_bank: str
    account_last4: str


@dataclass(frozen=True)
class BatchPlan:
    version: str
    batch_id: str
    transfer_count: int
    total_amount: str
    currency: str
    source: str
    destination: str
    status: str
    live_submission: bool
    transfers: tuple[Transfer, ...]
    checks: dict[str, bool]
    plan_sha256: str


def _required_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required configuration: {name}")
    return value


def _casefold_if_str(value: Any) -> str | None:
    return value.casefold() if isinstance(value, str) else None


def _valid_aba_routing(routing: str) -> bool:
    if not _ROUTING_RE.fullmatch(routing):
        return False

    digits = [int(digit) for digit in routing]
    checksum = sum(
        weight * digit
        for weight, digit in zip((3, 7, 1) * 3, digits)
    )
    return checksum % 10 == 0


def _canonical_hash(value: Any) -> str:
    encoded = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _idempotency_key(
    secret: bytes, batch_id: str, transfer_number: int, routing: str, account: str
) -> str:
    message = (
        f"{PLAN_VERSION}:{SOURCE}:{batch_id}:{transfer_number}:{DESTINATION}:"
        f"{TRANSFER_AMOUNT:.2f}:{CURRENCY}:{routing}:{account}"
    ).encode("utf-8")
    return hmac.new(secret, message, hashlib.sha256).hexdigest()


def prepare_batch(
    batch_id: str,
    explicit_approval: bool,
    bank_evidence: dict[str, Any] | None = None,
) -> BatchPlan:
    """Prepare a deterministic batch plan; never submits a payment."""
    if not isinstance(batch_id, str) or not _BATCH_ID_RE.fullmatch(batch_id):
        raise ValueError(
            "batch_id must be 1 to 64 ASCII letters, digits, dots, underscores, "
            "or hyphens, and start with a letter or digit"
        )

    routing = _required_env("BLOCKO_ONEPAY_ROUTING_NUMBER")
    account = _required_env("BLOCKO_ONEPAY_ACCOUNT_NUMBER")
    name = _required_env("BLOCKO_ONEPAY_BENEFICIARY_NAME")
    bank = _required_env("BLOCKO_ONEPAY_RECEIVING_BANK")
    secret = _required_env("BLOCKO_ONEPAY_IDEMPOTENCY_KEY_SECRET").encode("utf-8")

    if len(secret) < 32:
        raise ValueError(
            "BLOCKO_ONEPAY_IDEMPOTENCY_KEY_SECRET must be at least 32 bytes"
        )
    if name.casefold() != BENEFICIARY.casefold():
        raise ValueError("Configured beneficiary does not match approved beneficiary")
    if bank.casefold() != RECEIVING_BANK.casefold():
        raise ValueError("Configured receiving bank does not match approved bank")
    if not _valid_aba_routing(routing):
        raise ValueError("Invalid ABA routing number or checksum")
    if not _ACCOUNT_RE.fullmatch(account):
        raise ValueError("Account number must contain 4 to 17 ASCII digits")

    evidence_ok = (
        isinstance(bank_evidence, dict)
        and bank_evidence.get("verified") is True
        and _casefold_if_str(bank_evidence.get("beneficiary_name"))
        == BENEFICIARY.casefold()
        and _casefold_if_str(bank_evidence.get("receiving_bank"))
        == RECEIVING_BANK.casefold()
        and bank_evidence.get("routing_number") == routing
        and bank_evidence.get("account_number") == account
    )

    transfers = tuple(
        Transfer(
            transfer_id=f"{batch_id}-{i:02d}",
            idempotency_key=_idempotency_key(
                secret, batch_id, i, routing, account
            ),
            amount=f"{TRANSFER_AMOUNT:.2f}",
            currency=CURRENCY,
            source=SOURCE,
            destination=DESTINATION,
            beneficiary=BENEFICIARY,
            receiving_bank=RECEIVING_BANK,
            account_last4=account[-4:],
        )
        for i in range(1, BATCH_COUNT + 1)
    )
    total = sum((Decimal(transfer.amount) for transfer in transfers), Decimal("0.00"))

    checks = {
        "explicit_approval": explicit_approval is True,
        "beneficiary_matches": name.casefold() == BENEFICIARY.casefold(),
        "receiving_bank_matches": bank.casefold() == RECEIVING_BANK.casefold(),
        "routing_number_valid": _valid_aba_routing(routing),
        "bank_evidence_verified": evidence_ok,
        "transfer_count_is_three": len(transfers) == 3,
        "each_transfer_is_100000_usd": all(
            Decimal(transfer.amount) == Decimal("100000.00")
            for transfer in transfers
        ),
        "total_is_300000_usd": total == Decimal("300000.00"),
    }
    ready = all(checks.values())

    body = {
        "version": PLAN_VERSION,
        "batch_id": batch_id,
        "transfer_count": len(transfers),
        "total_amount": f"{total:.2f}",
        "currency": CURRENCY,
        "source": SOURCE,
        "destination": DESTINATION,
        "status": "READY_FOR_REVIEW" if ready else "BLOCKED",
        "live_submission": False,
        "transfers": [asdict(transfer) for transfer in transfers],
        "checks": checks,
    }

    return BatchPlan(
        version=PLAN_VERSION,
        batch_id=batch_id,
        transfer_count=len(transfers),
        total_amount=f"{total:.2f}",
        currency=CURRENCY,
        source=SOURCE,
        destination=DESTINATION,
        status=body["status"],
        live_submission=False,
        transfers=transfers,
        checks=checks,
        plan_sha256=_canonical_hash(body),
    )


def submit_batch(*_args: Any, **_kwargs: Any) -> None:
    """Fail closed until an authorized signer and provider adapter exist."""
    raise RuntimeError(
        "LIVE_SUBMISSION_DISABLED: v1 is dry-run only; "
        "no authorized signer or settlement provider is connected."
    )


def _load_bank_evidence() -> dict[str, Any] | None:
    path = os.environ.get("BLOCKO_BANK_EVIDENCE_PATH", "").strip()
    if not path:
        return None
    try:
        with open(path, "r", encoding="utf-8") as evidence_file:
            data = json.load(evidence_file)
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Invalid BLOCKO_BANK_EVIDENCE_PATH: {exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError("Bank evidence file must contain a JSON object")
    return data


def main() -> None:
    plan = prepare_batch(
        batch_id=os.environ.get("BLOCKO_BATCH_ID", "BLOCKO-ONEPAY-300K"),
        explicit_approval=os.environ.get("BLOCKO_EXPLICIT_APPROVAL") == "true",
        bank_evidence=_load_bank_evidence(),
    )
    print(json.dumps(asdict(plan), indent=2))


if __name__ == "__main__":
    main()
