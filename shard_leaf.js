"use strict";

const { createHash } = require("node:crypto");

const SUPPLIED_SHARD_LEAF = Object.freeze({
  record_type: "SHARD_LEAF",
  version: "BLOCKO_HASH_v1",
  leaf_id: "S0-P01",
  shard_id: "S0",
  pool_id: "P01",
  payload_hash: "42a8b7ddc038e24cd2d3efa8e5adeaa54d11e5f3b3e4483e326da5a7a98936dd",
});

const SUPPLIED_PAYLOAD = Object.freeze({
  amount: 190000000,
  asset_id: "ASSET123",
  leaf_id: "S0-P01",
  pool_id: "P01",
  shard_id: "S0",
  unit: "BASE_UNIT",
});

const SUPPLIED_LEAF_HASH =
  "c562b647ac6e49493c167d7fb74e2c9c2923f38ffb1f1644f1ea341a497fbcd1";

function sha256Json(value) {
  return createHash("sha256")
    .update(JSON.stringify(value))
    .digest("hex");
}

function sha256Payload(payload) {
  const canonical = Object.fromEntries(
    Object.keys(payload)
      .sort()
      .map((key) => [key, payload[key]]),
  );
  return sha256Json(canonical);
}

function verifyShardLeaf(payload, leafRecord, suppliedPayloadHash) {
  const payloadHash = sha256Payload(payload);

  return {
    payloadHash,
    payloadHashMatches:
      typeof suppliedPayloadHash === "string" &&
      payloadHash === suppliedPayloadHash,
    leafPayloadHashMatches:
      leafRecord.payload_hash === payloadHash,
  };
}

module.exports = {
  SUPPLIED_LEAF_HASH,
  SUPPLIED_PAYLOAD,
  SUPPLIED_SHARD_LEAF,
  sha256Payload,
  verifyShardLeaf,
};
