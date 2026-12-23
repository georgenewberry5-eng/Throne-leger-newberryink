import unittest

from zerohash_payouts import Config, prepare_batch


CONFIG = Config(
    environment="cert",
    payor_code="TEST_PAYOR",
    beneficiary_code="TEST_BENEFICIARY",
    external_account_id="TEST_ACCOUNT",
    asset="USDC",
)


class Blocko300kBatchTests(unittest.TestCase):
    def test_three_tranches_of_100k(self):
        plan = prepare_batch(
            "BLOCKO-300K-001",
            explicit_approval=False,
            config=CONFIG,
        )

        self.assertEqual(len(plan.transfers), 3)
        self.assertEqual(
            [transfer.amount for transfer in plan.transfers],
            ["100000.00", "100000.00", "100000.00"],
        )
        self.assertEqual(plan.total_amount, "300000.00")

    def test_tranche_ids_are_sequential(self):
        plan = prepare_batch("BLOCKO-300K-001", False, CONFIG)

        self.assertEqual(
            [transfer.transfer_id for transfer in plan.transfers],
            [
                "BLOCKO-300K-001-01",
                "BLOCKO-300K-001-02",
                "BLOCKO-300K-001-03",
            ],
        )

    def test_all_tranches_use_configured_asset(self):
        plan = prepare_batch("BLOCKO-300K-001", False, CONFIG)

        self.assertTrue(
            all(transfer.asset == "USDC" for transfer in plan.transfers)
        )

    def test_review_plan_cannot_be_live_ready(self):
        plan = prepare_batch("BLOCKO-300K-001", False, CONFIG)

        self.assertEqual(plan.status, "BLOCKED")
        self.assertFalse(plan.checks["explicit_approval"])

    def test_each_tranche_has_unique_idempotency_key(self):
        plan = prepare_batch("BLOCKO-300K-001", False, CONFIG)

        keys = [transfer.idempotency_key for transfer in plan.transfers]
        self.assertEqual(len(keys), len(set(keys)))


if __name__ == "__main__":
    unittest.main()
