"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");
const {
  SUPPLIED_LEAF_HASH,
  SUPPLIED_PAYLOAD,
  SUPPLIED_SHARD_LEAF,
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
    },
  );
});

test("supplied leaf hash is retained for external canonicalization", () => {
  assert.match(SUPPLIED_LEAF_HASH, /^[0-9a-f]{64}$/);
  assert.equal(SUPPLIED_LEAF_HASH.length, 64);
});
