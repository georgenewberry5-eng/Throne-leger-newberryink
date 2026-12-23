import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "verification" / "BLOCKO_GENESIS_WALLET_V001.json"


def load_manifest():
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def test_genesis_wallet_reference():
    data = load_manifest()
    assert data["genesis_wallet"]["anchor_block"] == 0
    assert data["genesis_wallet"]["address"] == (
        "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"
    )


def test_eight_shards():
    data = load_manifest()
    assert len(data["shards"]) == 8
    assert data["global_root"]["shard_count"] == 8


def test_fourteen_pools():
    data = load_manifest()
    pools = [
        pool
        for shard in data["shards"]
        for pool in shard["pools"]
    ]
    assert len(pools) == 14
    assert len(set(pools)) == 14
    assert set(pools) == {f"P{i:02d}" for i in range(1, 15)}
    assert data["global_root"]["pool_count"] == 14


def test_shard_total():
    data = load_manifest()
    total = sum(shard["units"] for shard in data["shards"])
    assert total == 1_465_900_000
    assert total == data["reported_total_units"]


def test_p01_exact_payload_hash():
    data = load_manifest()
    payload = json.dumps(
        data["exact_p01_payload"],
        separators=(",", ":"),
    ).encode()
    digest = hashlib.sha256(payload).hexdigest()
    assert digest == data["exact_p01_sha256"]


def test_originals_preserved():
    data = load_manifest()
    assert data["controls"]["original_records_overwritten"] is False
    assert data["controls"]["automatic_transfers"] is False
    assert data["controls"]["on_chain_actions"] is False
