-- BLOCKO Genesis Wallet V001
-- Additive evidence registration only.
-- No transfer, mint, burn, or settlement.

BEGIN TRANSACTION;

CREATE TABLE IF NOT EXISTS blocko_genesis_wallet_v001 (
    record_id TEXT PRIMARY KEY,
    wallet_address TEXT NOT NULL,
    anchor_block INTEGER NOT NULL,
    creator_wallet TEXT NOT NULL,
    network TEXT NOT NULL,
    merkle_root_prefix TEXT NOT NULL,
    shard_count INTEGER NOT NULL,
    pool_count INTEGER NOT NULL,
    reported_total_units INTEGER NOT NULL,
    verification_status TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS blocko_shard_pool_v001 (
    shard_id TEXT NOT NULL,
    pool_id TEXT NOT NULL,
    reported_units INTEGER NOT NULL,
    leaf_hash_prefix TEXT NOT NULL,
    shard_root_prefix TEXT NOT NULL,
    evidence_status TEXT NOT NULL,
    PRIMARY KEY (shard_id, pool_id),
    UNIQUE (pool_id),
    CHECK (
      pool_id IN (
        'P01','P02','P03','P04','P05','P06','P07',
        'P08','P09','P10','P11','P12','P13','P14'
      )
    )
);

INSERT OR IGNORE INTO blocko_genesis_wallet_v001 (
    record_id,
    wallet_address,
    anchor_block,
    creator_wallet,
    network,
    merkle_root_prefix,
    shard_count,
    pool_count,
    reported_total_units,
    verification_status
) VALUES (
    'BLOCKO-GENESIS-V001',
    '1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa',
    0,
    'CW-001',
    'Nero',
    'e1b49f5da42c6e9f34ab0918c7f4e20d...',
    8,
    14,
    1465900000,
    'STRUCTURE_RECORDED_HASH_RECOMPUTATION_PENDING'
);

COMMIT;
