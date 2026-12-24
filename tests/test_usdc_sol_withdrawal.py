import unittest

from src.lib.bitcoin.usdc_sol_withdrawal import (
    WithdrawalPreflightError,
    execute_usdc_sol_withdrawal,
    validate_withdrawal_context,
)


VALID_ADDRESS = "11111111111111111111111111111111"


def account(**overrides):
    value = {
        "verified": True,
        "status": "active",
        "asset": "USDC.SOL",
        "network": "SOLANA",
        "destination_address": VALID_ADDRESS,
    }
    value.update(overrides)
    return value


def quote(**overrides):
    value = {
        "withdrawal_quote_id": "quote-test-001",
        "destination_address": VALID_ADDRESS,
        "asset": "USDC.SOL",
        "network": "SOLANA",
        "status": "open",
        "amount": "25.00",
        "network_fee_asset": "SOL",
    }
    value.update(overrides)
    return value


class UsdcSolWithdrawalTests(unittest.TestCase):
    def test_valid_context(self):
        result = validate_withdrawal_context(
            asset="USDC.SOL",
            withdrawal_quote=quote(),
            external_account=account(),
        )
        self.assertEqual(result["withdrawal_quote_id"], "quote-test-001")

    def test_unverified_account_rejected(self):
        with self.assertRaises(WithdrawalPreflightError):
            validate_withdrawal_context(
                asset="USDC.SOL",
                withdrawal_quote=quote(),
                external_account=account(verified=False),
            )

    def test_inactive_account_rejected(self):
        with self.assertRaises(WithdrawalPreflightError):
            validate_withdrawal_context(
                asset="USDC.SOL",
                withdrawal_quote=quote(),
                external_account=account(status="pending"),
            )

    def test_destination_mismatch_rejected(self):
        with self.assertRaises(WithdrawalPreflightError):
            validate_withdrawal_context(
                asset="USDC.SOL",
                withdrawal_quote=quote(destination_address="different"),
                external_account=account(),
            )

    def test_closed_quote_rejected(self):
        with self.assertRaises(WithdrawalPreflightError):
            validate_withdrawal_context(
                asset="USDC.SOL",
                withdrawal_quote=quote(status="expired"),
                external_account=account(),
            )

    def test_invalid_amount_rejected(self):
        with self.assertRaises(WithdrawalPreflightError):
            validate_withdrawal_context(
                asset="USDC.SOL",
                withdrawal_quote=quote(amount="0"),
                external_account=account(),
            )

    def test_mismatched_network_fee_asset_rejected(self):
        with self.assertRaises(WithdrawalPreflightError):
            validate_withdrawal_context(
                asset="USDC.SOL",
                withdrawal_quote=quote(network_fee_asset="BTC"),
                external_account=account(),
            )

    def test_missing_network_fee_asset_rejected(self):
        withdrawal_quote = quote()
        del withdrawal_quote["network_fee_asset"]
        with self.assertRaises(WithdrawalPreflightError):
            validate_withdrawal_context(
                asset="USDC.SOL",
                withdrawal_quote=withdrawal_quote,
                external_account=account(),
            )

    def test_no_submission_without_approval(self):
        calls = []

        with self.assertRaises(WithdrawalPreflightError):
            execute_usdc_sol_withdrawal(
                asset="USDC.SOL",
                withdrawal_quote=quote(),
                external_account_id="external-1",
                resolve_external_account=lambda _: account(),
                submit_withdrawal=lambda *args: calls.append(args),
                explicit_approval=False,
                live_enabled=True,
            )

        self.assertEqual(calls, [])

    def test_no_submission_when_live_disabled(self):
        calls = []

        with self.assertRaises(WithdrawalPreflightError):
            execute_usdc_sol_withdrawal(
                asset="USDC.SOL",
                withdrawal_quote=quote(),
                external_account_id="external-1",
                resolve_external_account=lambda _: account(),
                submit_withdrawal=lambda *args: calls.append(args),
                explicit_approval=True,
                live_enabled=False,
            )

        self.assertEqual(calls, [])

    def test_invalid_context_never_reaches_submission(self):
        calls = []

        with self.assertRaises(WithdrawalPreflightError):
            execute_usdc_sol_withdrawal(
                asset="USDC.SOL",
                withdrawal_quote=quote(status="expired"),
                external_account_id="external-1",
                resolve_external_account=lambda _: account(),
                submit_withdrawal=lambda *args: calls.append(args),
                explicit_approval=True,
                live_enabled=True,
            )

        self.assertEqual(calls, [])

    def test_valid_request_submits_once(self):
        calls = []

        result = execute_usdc_sol_withdrawal(
            asset="USDC.SOL",
            withdrawal_quote=quote(),
            external_account_id="external-1",
            resolve_external_account=lambda _: account(),
            submit_withdrawal=lambda *args: (
                calls.append(args) or {"status": "accepted"}
            ),
            explicit_approval=True,
            live_enabled=True,
        )

        self.assertEqual(calls, [("quote-test-001", VALID_ADDRESS)])
        self.assertEqual(result, {"status": "accepted"})


if __name__ == "__main__":
    unittest.main()
