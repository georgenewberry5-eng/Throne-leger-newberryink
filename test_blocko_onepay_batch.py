import json
import os
import unittest
from dataclasses import asdict
from unittest.mock import patch

from blocko_onepay_batch import (
    BENEFICIARY,
    RECEIVING_BANK,
    _valid_aba_routing,
    prepare_batch,
    submit_batch,
)


class PrepareBatchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.environment = patch.dict(
            os.environ,
            {
                "BLOCKO_ONEPAY_ROUTING_NUMBER": "021000021",
                "BLOCKO_ONEPAY_ACCOUNT_NUMBER": "1234567890",
                "BLOCKO_ONEPAY_BENEFICIARY_NAME": BENEFICIARY,
                "BLOCKO_ONEPAY_RECEIVING_BANK": RECEIVING_BANK,
                "BLOCKO_ONEPAY_IDEMPOTENCY_KEY_SECRET": "deployment-secret-" * 3,
            },
            clear=True,
        )
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def evidence(self, **overrides: object) -> dict[str, object]:
        return {
            "verified": True,
            "beneficiary_name": BENEFICIARY,
            "receiving_bank": RECEIVING_BANK,
            "routing_number": "021000021",
            "account_number": "1234567890",
            **overrides,
        }

    def test_valid_plan_is_ready_but_never_live(self) -> None:
        plan = prepare_batch("test-batch-01", True, self.evidence())

        self.assertEqual(plan.status, "READY_FOR_REVIEW")
        self.assertEqual(plan.transfer_count, 3)
        self.assertEqual(plan.total_amount, "300000.00")
        self.assertFalse(plan.live_submission)
        self.assertEqual(plan.transfers[0].account_last4, "7890")
        self.assertNotIn(
            "1234567890",
            json.dumps([asdict(transfer) for transfer in plan.transfers]),
        )
        self.assertTrue(all(plan.checks.values()))
        self.assertEqual(len({t.idempotency_key for t in plan.transfers}), 3)

    def test_missing_or_mismatched_bank_evidence_blocks_plan(self) -> None:
        for evidence in (None, self.evidence(account_number="0000000000")):
            with self.subTest(evidence=evidence):
                plan = prepare_batch("test-batch-01", True, evidence)
                self.assertEqual(plan.status, "BLOCKED")
                self.assertFalse(plan.checks["bank_evidence_verified"])

    def test_explicit_approval_must_be_boolean_true(self) -> None:
        plan = prepare_batch("test-batch-01", 1, self.evidence())

        self.assertEqual(plan.status, "BLOCKED")
        self.assertFalse(plan.checks["explicit_approval"])

    def test_invalid_routing_checksum_is_rejected(self) -> None:
        self.assertTrue(_valid_aba_routing("021000021"))
        self.assertFalse(_valid_aba_routing("021000022"))
        with patch.dict(os.environ, {"BLOCKO_ONEPAY_ROUTING_NUMBER": "021000022"}):
            with self.assertRaisesRegex(ValueError, "checksum"):
                prepare_batch("test-batch-01", True, self.evidence())

    def test_invalid_batch_id_and_short_secret_are_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "batch_id"):
            prepare_batch("../batch", True, self.evidence())

        with patch.dict(os.environ, {"BLOCKO_ONEPAY_IDEMPOTENCY_KEY_SECRET": "short"}):
            with self.assertRaisesRegex(ValueError, "at least 32 bytes"):
                prepare_batch("test-batch-01", True, self.evidence())

    def test_submit_remains_disabled(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "LIVE_SUBMISSION_DISABLED"):
            submit_batch(object(), object(), object())


if __name__ == "__main__":
    unittest.main()
