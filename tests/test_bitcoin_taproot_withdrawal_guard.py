import unittest

from src.lib.bitcoin.bitcoin_taproot_withdrawal_guard import (
    validate_usdc_sol_withdrawal_destination,
)


class UsdcSolWithdrawalGuardTests(unittest.TestCase):
    def test_accepts_solana_destination_and_sol_fee_asset(self):
        validate_usdc_sol_withdrawal_destination(
            "USDC.SOL",
            "11111111111111111111111111111111",
            network_fee_asset="SOL",
        )

    def test_rejects_bitcoin_taproot_destination(self):
        for address in (
            "bc1p" + "q" * 58,
            "tb1p" + "q" * 58,
            "bcrt1p" + "q" * 58,
        ):
            with self.subTest(address=address[:5]):
                with self.assertRaisesRegex(ValueError, "Bitcoin Taproot"):
                    validate_usdc_sol_withdrawal_destination("USDC.SOL", address)

    def test_rejects_unknown_or_unresolved_destination(self):
        with self.assertRaisesRegex(ValueError, "valid Solana address"):
            validate_usdc_sol_withdrawal_destination(
                "USDC.SOL",
                "RecipientWalletAddressHere",
            )

    def test_rejects_fee_asset_from_another_network(self):
        with self.assertRaisesRegex(ValueError, "fees must be denominated in SOL"):
            validate_usdc_sol_withdrawal_destination(
                "USDC.SOL",
                "11111111111111111111111111111111",
                network_fee_asset="BTC",
            )

    def test_rejects_unsupported_asset_instead_of_skipping_validation(self):
        with self.assertRaisesRegex(ValueError, "only accepts the USDC.SOL asset"):
            validate_usdc_sol_withdrawal_destination(
                "USDC",
                "11111111111111111111111111111111",
            )


if __name__ == "__main__":
    unittest.main()
