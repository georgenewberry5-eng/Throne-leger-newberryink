import os
import unittest
from unittest.mock import patch

from zerohash_payouts import (
    Config,
    PartialBatchError,
    ProviderError,
    prepare_batch,
    submit_batch,
)


CONFIG = Config(
    environment="prod",
    payor_code="PAYOR",
    beneficiary_code="BENEFICIARY",
    external_account_id="ACCOUNT",
)


class FakeClient:
    def __init__(self, fail_validation=None, fail_submission=None):
        self.config = CONFIG
        self.fail_validation = fail_validation
        self.fail_submission = fail_submission
        self.events = []

    def validate(self, transfer):
        self.events.append(("validate", transfer.transfer_id))
        if transfer.transfer_id == self.fail_validation:
            raise ProviderError("preflight failed")
        return {"transfer_id": transfer.transfer_id, "validated": True}

    def submit(self, transfer):
        self.events.append(("submit", transfer.transfer_id))
        if transfer.transfer_id == self.fail_submission:
            raise ProviderError("submit failed")
        return {
            "transfer_id": transfer.transfer_id,
            "payout_id": f"payout-{transfer.transfer_id}",
            "status": "accepted",
        }


class ZeroHashBatchTests(unittest.TestCase):
    def setUp(self):
        self.plan = prepare_batch("batch-1", True, CONFIG)

    def test_originator_changes_idempotency_key(self):
        with_originator = Config(
            environment="cert",
            payor_code="PAYOR",
            beneficiary_code="BENEFICIARY",
            external_account_id="ACCOUNT",
            originator_code="ORIGINATOR",
        )
        self.assertNotEqual(
            self.plan.transfers[0].idempotency_key,
            prepare_batch("batch-1", True, with_originator)
            .transfers[0]
            .idempotency_key,
        )

    def test_rejects_modified_plan_before_preflight(self):
        self.plan.checks["explicit_approval"] = False
        client = FakeClient()
        with patch.dict(os.environ, {"BLOCKO_ONEPAY_LIVE_ENABLED": "true"}):
            with self.assertRaisesRegex(ValueError, "integrity"):
                submit_batch(self.plan, client, True)
        self.assertEqual(client.events, [])

    def test_rejects_client_configuration_mismatch(self):
        other_config = Config(
            environment="prod",
            payor_code="OTHER",
            beneficiary_code="BENEFICIARY",
            external_account_id="ACCOUNT",
        )
        client = FakeClient()
        client.config = other_config
        with patch.dict(os.environ, {"BLOCKO_ONEPAY_LIVE_ENABLED": "true"}):
            with self.assertRaisesRegex(ValueError, "does not match"):
                submit_batch(self.plan, client, True)
        self.assertEqual(client.events, [])

    def test_preflights_every_transfer_before_submitting_any(self):
        client = FakeClient()
        with patch.dict(os.environ, {"BLOCKO_ONEPAY_LIVE_ENABLED": "true"}):
            result = submit_batch(self.plan, client, True)
        self.assertEqual(result["validated_count"], 3)
        self.assertEqual(result["accepted_count"], 3)
        self.assertFalse(result["settled"])
        self.assertEqual(
            [kind for kind, _ in client.events],
            ["validate", "validate", "validate", "submit", "submit", "submit"],
        )

    def test_preflight_failure_submits_nothing(self):
        client = FakeClient(fail_validation="batch-1-02")
        with patch.dict(os.environ, {"BLOCKO_ONEPAY_LIVE_ENABLED": "true"}):
            with self.assertRaisesRegex(ProviderError, "preflight failed"):
                submit_batch(self.plan, client, True)
        self.assertFalse(any(kind == "submit" for kind, _ in client.events))

    def test_partial_submission_reports_only_confirmed_acceptances(self):
        client = FakeClient(fail_submission="batch-1-02")
        with patch.dict(os.environ, {"BLOCKO_ONEPAY_LIVE_ENABLED": "true"}):
            with self.assertRaises(PartialBatchError) as raised:
                submit_batch(self.plan, client, True)
        self.assertEqual(len(raised.exception.accepted), 1)

    def test_live_submission_requires_both_explicit_gates(self):
        client = FakeClient()
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(PermissionError, "not enabled"):
                submit_batch(self.plan, client, True)
        with patch.dict(os.environ, {"BLOCKO_ONEPAY_LIVE_ENABLED": "true"}):
            with self.assertRaisesRegex(PermissionError, "Explicit approval"):
                submit_batch(self.plan, client, False)
        self.assertEqual(client.events, [])

    def test_batch_without_plan_approval_is_blocked(self):
        plan = prepare_batch("batch-1", False, CONFIG)
        client = FakeClient()
        with patch.dict(os.environ, {"BLOCKO_ONEPAY_LIVE_ENABLED": "true"}):
            with self.assertRaisesRegex(PermissionError, "blocked"):
                submit_batch(plan, client, True)
        self.assertEqual(client.events, [])

    def test_live_submission_requires_production_environment(self):
        cert_config = Config(
            environment="cert",
            payor_code="PAYOR",
            beneficiary_code="BENEFICIARY",
            external_account_id="ACCOUNT",
        )
        plan = prepare_batch("batch-1", True, cert_config)
        client = FakeClient()
        client.config = cert_config
        with patch.dict(os.environ, {"BLOCKO_ONEPAY_LIVE_ENABLED": "true"}):
            with self.assertRaisesRegex(PermissionError, "ZEROHASH_ENV=prod"):
                submit_batch(plan, client, True)
        self.assertEqual(client.events, [])


if __name__ == "__main__":
    unittest.main()
