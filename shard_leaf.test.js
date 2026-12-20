"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");
const {
  SUPPLIED_LEAF_HASH,
  SUPPLIED_PAYLOAD,
  SUPPLIED_SHARD_LEAF,
  sha256LeafRecord,
  sha256Payload,
  verifyShardLeaf,
} = require("./shard_leaf");

test("supplied shard payload hash is correct", () => {
  assert.equal(
    sha256Payload(SUPPLIED_PAYLOAD),
    "42a8b7ddc038e24cd2d3efa8e5adeaa54d11e5f3b3e4483e326da5a7a98936dd",
  );

  assert.deepEqual(
    verifyShardLeaf(
      SUPPLIED_PAYLOAD,
      SUPPLIED_SHARD_LEAF,
      SUPPLIED_SHARD_LEAF.payload_hash,
    ),
    {
      payloadHash:
        "42a8b7ddc038e24cd2d3efa8e5adeaa54d11e5f3b3e4483e326da5a7a98936dd",
      payloadHashMatches: true,
      leafPayloadHashMatches: true,
      leafHash:
        "b142bb792500d7d51f9ce39c8225eaf5e1908ddb4577881e86a989ad03e6076e",
    },
  );
});

test("supplied leaf hash matches the serialized leaf record", () => {
  assert.equal(sha256LeafRecord(SUPPLIED_SHARD_LEAF), SUPPLIED_LEAF_HASH);
});
