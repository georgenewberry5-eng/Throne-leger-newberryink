"""Fail-closed USDC.SOL withdrawal orchestration."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from decimal import Decimal, InvalidOperation
from typing import Any

from src.lib.bitcoin.bitcoin_taproot_withdrawal_guard import (
    validate_usdc_sol_withdrawal_destination,
)


class WithdrawalPreflightError(ValueError):
    """Raised when withdrawal validation fails."""


def _required_text(record: Mapping[str, Any], key: str) -> str:
    value = record.get(key)
    if not isinstance(value, str) or not value.strip():
        raise WithdrawalPreflightError(f"Missing required {key}.")
    return value.strip()


def _positive_amount(value: Any) -> Decimal:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise WithdrawalPreflightError(
            "Quote amount must be a valid decimal."
        ) from None

    if not amount.is_finite() or amount <= 0:
        raise WithdrawalPreflightError(
            "Quote amount must be greater than zero."
        )
    return amount


def validate_withdrawal_context(
    *,
    asset: str,
    withdrawal_quote: Mapping[str, Any],
    external_account: Mapping[str, Any],
) -> dict[str, str]:
    if not isinstance(asset, str) or asset.strip().upper() != "USDC.SOL":
        raise WithdrawalPreflightError(
            "Only USDC.SOL withdrawals are supported."
        )
    if not isinstance(withdrawal_quote, Mapping):
        raise WithdrawalPreflightError("Withdrawal quote must be a mapping.")
    if not isinstance(external_account, Mapping):
        raise WithdrawalPreflightError("External account must be a mapping.")

    if external_account.get("verified") is not True:
        raise WithdrawalPreflightError(
            "Destination account is not independently verified."
        )
    if _required_text(external_account, "status").lower() != "active":
        raise WithdrawalPreflightError(
            "Destination account is not active."
        )
    if _required_text(external_account, "asset").upper() != "USDC.SOL":
        raise WithdrawalPreflightError(
            "Destination account asset does not match USDC.SOL."
        )
    if _required_text(external_account, "network").upper() != "SOLANA":
        raise WithdrawalPreflightError(
            "Destination account network must be Solana."
        )

    destination = _required_text(external_account, "destination_address")
    quote_id = _required_text(withdrawal_quote, "withdrawal_quote_id")
    quote_destination = _required_text(
        withdrawal_quote, "destination_address"
    )
    quote_asset = _required_text(withdrawal_quote, "asset")
    quote_network = _required_text(withdrawal_quote, "network")
    quote_status = _required_text(withdrawal_quote, "status")
    fee_asset = _required_text(withdrawal_quote, "network_fee_asset")

    if quote_status.lower() not in {"open", "quoted", "ready"}:
        raise WithdrawalPreflightError(
            "Withdrawal quote is not open for execution."
        )
    if quote_asset.upper() != "USDC.SOL":
        raise WithdrawalPreflightError("Withdrawal quote asset mismatch.")
    if quote_network.upper() != "SOLANA":
        raise WithdrawalPreflightError("Withdrawal quote network mismatch.")
    if quote_destination != destination:
        raise WithdrawalPreflightError(
            "Quote destination does not match the verified account."
        )

    _positive_amount(withdrawal_quote.get("amount"))

    try:
        validate_usdc_sol_withdrawal_destination(
            "USDC.SOL",
            destination,
            network_fee_asset=fee_asset,
        )
    except ValueError as exc:
        raise WithdrawalPreflightError(str(exc)) from exc

    return {
        "withdrawal_quote_id": quote_id,
        "destination_address": destination,
        "asset": "USDC.SOL",
        "network": "SOLANA",
    }


def execute_usdc_sol_withdrawal(
    *,
    asset: str,
    withdrawal_quote: Mapping[str, Any],
    external_account_id: str,
    resolve_external_account: Callable[[str], Mapping[str, Any]],
    submit_withdrawal: Callable[[str, str], Any],
    explicit_approval: bool = False,
    live_enabled: bool = False,
) -> Any:
    """Execute only after approval and complete preflight validation."""
    if explicit_approval is not True:
        raise WithdrawalPreflightError("Explicit approval is required.")
    if live_enabled is not True:
        raise WithdrawalPreflightError("Live withdrawal execution is disabled.")
    if not isinstance(external_account_id, str) or not external_account_id.strip():
        raise WithdrawalPreflightError(
            "A registered external_account_id is required."
        )

    account = resolve_external_account(external_account_id.strip())
    if not isinstance(account, Mapping):
        raise WithdrawalPreflightError(
            "External account resolver returned an invalid record."
        )

    validated = validate_withdrawal_context(
        asset=asset,
        withdrawal_quote=withdrawal_quote,
        external_account=account,
    )

    return submit_withdrawal(
        validated["withdrawal_quote_id"],
        validated["destination_address"],
    )
