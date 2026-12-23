import unittest

from blocko_payment_verification import (
    RECOVERED_P01_PAYLOAD,
    RECOVERED_P01_SHA256,
    verify_recovered_p01_payload,
)


class RecoveredP01PayloadTests(unittest.TestCase):
    def test_exact_recovered_payload_matches_reference(self):
        result = verify_recovered_p01_payload(RECOVERED_P01_PAYLOAD)

        self.assertTrue(result["matches_recovered_p01"])
        self.assertEqual(result["payload_sha256"], RECOVERED_P01_SHA256)
        self.assertEqual(result["status"], "P01_PAYLOAD_HASH_MATCH")
        self.assertFalse(result["historical_references_verified"])
        self.assertEqual(result["enterprise_root_status"], "PENDING")
        self.assertEqual(result["pool_root_status"], "PENDING")
        self.assertEqual(
            result["manifest_status"],
            "14_POOL_SNAPSHOT_HASH_RECOMPUTATION_PENDING",
        )
        self.assertEqual(
            result["pool_ids"],
            [f"P{i:02d}" for i in range(1, 15)],
        )

    def test_modified_payload_does_not_match_and_offramp_stays_blocked(self):
        payload = dict(RECOVERED_P01_PAYLOAD, amount=190000001)

        result = verify_recovered_p01_payload(payload)

        self.assertFalse(result["matches_recovered_p01"])
        self.assertEqual(result["status"], "P01_PAYLOAD_HASH_MISMATCH")
        self.assertEqual(result["pool_root_status"], "PENDING")
        self.assertEqual(result["shard_root_status"], "PENDING")
        self.assertEqual(
            result["offramp_readiness"],
            "BLOCKED_PENDING_ROOTS_AND_BANK_CONFIRMATION",
        )

    def test_non_object_payload_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "JSON object"):
            verify_recovered_p01_payload([])


if __name__ == "__main__":
    unittest.main()
