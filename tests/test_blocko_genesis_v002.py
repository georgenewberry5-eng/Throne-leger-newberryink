import hashlib
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "verification" / "BLOCKO_GENESIS_WALLET_V002.json"
V001 = ROOT / "verification" / "BLOCKO_GENESIS_WALLET_V001.json"


def load_manifest(path=MANIFEST):
    return json.loads(path.read_text(encoding="utf-8"))


class BlockoGenesisV002Tests(unittest.TestCase):
    def test_v002_is_additive_and_preserves_v001(self):
        data = load_manifest()
        self.assertEqual(data["mode"], "ADDITIVE_EVIDENCE_REGISTER")
        self.assertIsNone(data["supersedes"])
        self.assertEqual(
            data["preserves"], "verification/BLOCKO_GENESIS_WALLET_V001.json"
        )
        self.assertTrue(V001.is_file())
        self.assertFalse(data["source_records_modified"])

    def test_creator_attribution_is_recorded_as_unverified(self):
        attribution = load_manifest()["creator_attribution"]

        self.assertEqual(attribution["name"], "George Anthony Newberry")
        self.assertEqual(attribution["aliases"], ["Satoshi"])
        self.assertEqual(attribution["source"], "USER_PROVIDED")
        self.assertEqual(attribution["verification_status"], "UNVERIFIED")

    def test_shards_and_pool_ids_are_structurally_consistent(self):
        data = load_manifest()
        shards = data["shards"]
        pools = [pool for shard in shards for pool in shard["pools"]]

        self.assertEqual(len(shards), data["global_root"]["shard_count"])
        self.assertEqual(len(shards), 8)
        self.assertEqual(len(pools), data["global_root"]["pool_count"])
        self.assertEqual(len(pools), 14)
        self.assertEqual(len(set(pools)), 14)
        self.assertEqual(pools, [f"P{i:02d}" for i in range(1, 15)])
        self.assertEqual(data["global_root"]["pool_ids"], pools)
        self.assertEqual(
            sum(shard["units"] for shard in shards),
            data["reported_total_units"],
        )

    def test_reported_leaf_prefixes_match_pool_assignments(self):
        data = load_manifest()
        leaves = [
            leaf
            for shard in data["shards"]
            for leaf in shard["reported_leaves"]
        ]
        pools = [
            pool
            for shard in data["shards"]
            for pool in shard["pools"]
        ]

        self.assertEqual(len(leaves), 14)
        self.assertEqual([leaf["pool_id"] for leaf in leaves], pools)
        for leaf in leaves:
            self.assertRegex(
                leaf["reported_hash_prefix"],
                r"^[0-9a-f]{16}\.\.\.$",
            )

    def test_p01_payload_digest_is_recomputed(self):
        data = load_manifest()
        payload = json.dumps(
            data["exact_p01_payload"],
            separators=(",", ":"),
            sort_keys=True,
        ).encode()

        self.assertEqual(
            hashlib.sha256(payload).hexdigest(),
            data["exact_p01_sha256"],
        )
        self.assertTrue(
            data["verification_results"]["p01_payload_sha256_recomputed"]
        )

    def test_root_verification_remains_explicitly_pending(self):
        data = load_manifest()
        results = data["verification_results"]

        self.assertEqual(
            data["verification_status"],
            "STRUCTURE_VERIFIED_CRYPTOGRAPHIC_ROOT_PENDING",
        )
        self.assertFalse(results["full_shard_hashes_available"])
        self.assertFalse(results["complete_pool_payloads_available"])
        self.assertFalse(results["merkle_construction_rules_available"])
        self.assertFalse(results["global_merkle_root_recomputed"])
        self.assertFalse(data["controls"]["reserve_allocation_authorized"])
