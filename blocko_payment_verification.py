"""Verify wire details and recovered shard payloads; never submit a payment.

Set BLOCKO_RECEIVING_BANK, BLOCKO_ROUTING_NUMBER, BLOCKO_ACCOUNT_NUMBER, and
BLOCKO_BENEFICIARY_NAME to the expected receiving-account details.
"""

import base64
import hashlib
import json
import os
from dataclasses import dataclass
from decimal import Decimal
from typing import Optional


RECOVERED_P01_PAYLOAD = {
    "amount": 190000000,
    "asset_id": "ASSET123",
    "leaf_id": "S0-P01",
    "pool_id": "P01",
    "shard_id": "S0",
    "unit": "BASE_UNIT",
}
RECOVERED_P01_SHA256 = (
    "42a8b7ddc038e24cd2d3efa8e5adeaa54d11e5f3b3e4483e326da5a7a98936dd"
)
RECOVERED_P01_BASE64URL = (
    "Qqi33cA44kzS0--o5a3qpU0R5fOz5Eg-Mm2lp6mJNt0"
)
HISTORICAL_POOL_SHARD_REFERENCES = {
    "POOL-001": ("SHARD-001", "SHARD-002"),
    "POOL-002": ("SHARD-003", "SHARD-004"),
    "POOL-003": ("SHARD-005", "SHARD-006"),
    "POOL-004": ("SHARD-007", "SHARD-008"),
    "POOL-006": ("SHARD-013", "SHARD-014", "SHARD-015", "SHARD-016"),
}


@dataclass
class WirePayment:
    amount: Decimal
    currency: str
    source: str
    destination: str
    beneficiary_account: str
    routing_instructions: dict
    explicit_approval: bool
    idempotency_key: str


@dataclass
class VerificationResult:
    passed: bool
    checks: dict
    status: str


def verify_recovered_p01_payload(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("Shard payload must be a JSON object")

    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    digest = hashlib.sha256(encoded).digest()
    digest_hex = digest.hex()
    digest_base64url = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    matches_reference = (
        payload == RECOVERED_P01_PAYLOAD
        and digest_hex == RECOVERED_P01_SHA256
        and digest_base64url == RECOVERED_P01_BASE64URL
    )

    return {
        "payload_sha256": digest_hex,
        "payload_base64url": digest_base64url,
        "matches_recovered_p01": matches_reference,
        "status": (
            "P01_PAYLOAD_HASH_MATCH"
            if matches_reference
            else "P01_PAYLOAD_HASH_MISMATCH"
        ),
        "historical_pool_shard_references": {
            pool_id: list(shard_ids)
            for pool_id, shard_ids in HISTORICAL_POOL_SHARD_REFERENCES.items()
        },
        "historical_references_verified": False,
        "enterprise_root_status": "PENDING",
        "pool_root_status": "PENDING",
        "shard_root_status": "PENDING",
        "manifest_status": "14_POOL_SNAPSHOT_HASH_RECOMPUTATION_PENDING",
        "pool_count": 14,
        "pool_ids": [f"P{number:02d}" for number in range(1, 15)],
        "offramp_readiness": "BLOCKED_PENDING_ROOTS_AND_BANK_CONFIRMATION",
    }


def expected_wire_values() -> dict:
    required = {
        "receiving_bank": os.environ.get("BLOCKO_RECEIVING_BANK"),
        "routing_number": os.environ.get("BLOCKO_ROUTING_NUMBER"),
        "account_number": os.environ.get("BLOCKO_ACCOUNT_NUMBER"),
        "beneficiary_name": os.environ.get("BLOCKO_BENEFICIARY_NAME"),
    }
    missing = [name for name, value in required.items() if not value]
    if missing:
        variables = ", ".join(f"BLOCKO_{name.upper()}" for name in missing)
        raise RuntimeError(
            f"Required environment variables are missing: {variables}"
        )

    return {
        "amount": Decimal("1.00"),
        "currency": "USD",
        "source": "JPMORGAN_CHASE",
        "destination": "ONEPAY",
        **required,
    }


def verify_wire_checks(
    payment: WirePayment, bank_evidence: Optional[dict] = None
) -> VerificationResult:
    expected = expected_wire_values()
    routing = payment.routing_instructions

    checks = {
        "amount": payment.amount == expected["amount"],
        "currency": payment.currency == expected["currency"],
        "source": payment.source == expected["source"],
        "destination": payment.destination == expected["destination"],
        "receiving_bank": (
            routing.get("receiving_bank") == expected["receiving_bank"]
        ),
        "routing_number": (
            routing.get("routing_number") == expected["routing_number"]
        ),
        "account_matches": (
            payment.beneficiary_account
            == routing.get("account_number")
            == expected["account_number"]
        ),
        "beneficiary": (
            routing.get("beneficiary_name") == expected["beneficiary_name"]
        ),
        "explicit_approval": payment.explicit_approval is True,
        "idempotency_key": (
            isinstance(payment.idempotency_key, str)
            and bool(payment.idempotency_key.strip())
        ),
    }

    # Matching account details alone do not prove account ownership.
    checks["bank_evidence"] = (
        isinstance(bank_evidence, dict)
        and bank_evidence.get("verified") is True
        and bank_evidence.get("account_number") == payment.beneficiary_account
        and bank_evidence.get("routing_number")
        == routing.get("routing_number")
    )

    passed = all(checks.values())
    return VerificationResult(
        passed=passed,
        checks=checks,
        status=(
            "VERIFIED_FOR_REVIEW"
            if passed
            else "BLOCKED_PENDING_VERIFICATION"
        ),
    )


def verify_wire(
    payment: WirePayment, bank_evidence: Optional[dict] = None
) -> dict:
    result = verify_wire_checks(payment, bank_evidence)
    return {
        "passed": result.passed,
        "status": result.status,
        "checks": result.checks,
        "live_submission": False,
        "requires_bank_confirmation": not result.checks["bank_evidence"],
    }


def audit_digest(payment: WirePayment) -> str:
    record = {
        "amount": str(payment.amount),
        "currency": payment.currency,
        "source": payment.source,
        "destination": payment.destination,
        "account": payment.beneficiary_account,
        "idempotency_key": payment.idempotency_key,
    }
    encoded = json.dumps(record, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


if __name__ == "__main__":
    expected = expected_wire_values()
    account_number = expected["account_number"]
    payment = WirePayment(
        amount=expected["amount"],
        currency=expected["currency"],
        source=expected["source"],
        destination=expected["destination"],
        beneficiary_account=account_number,
        routing_instructions={
            "receiving_bank": expected["receiving_bank"],
            "routing_number": expected["routing_number"],
            "account_number": account_number,
            "beneficiary_name": expected["beneficiary_name"],
        },
        explicit_approval=True,
        idempotency_key="BLOCKO-ONEPAY-TEST-1USD-20261219",
    )

    result = verify_wire(payment)
    print("Verification:", result["status"])
    print(json.dumps(result["checks"], indent=2))
    print("Audit SHA256:", audit_digest(payment))
    print("LIVE SUBMISSION: DISABLED")
