"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");
const {
  ApiGateway,
  Blockchain,
  OPCODES,
  ScriptBytecodeEngine,
} = require("./ledger");

function setup() {
  const blockchain = new Blockchain();
  const entries = [];
  const apiGateway = new ApiGateway(blockchain, entries);
  return { blockchain, entries, apiGateway };
}

function validPayload(overrides = {}) {
  return {
    id: "tx-control-001",
    date: "2026-10-30",
    category: "Control",
    type: "income",
    description: "Validation control transaction",
    amount: 500,
    fee: 5,
    ...overrides,
  };
}

test("accepts, commits, and exactly preserves one valid transaction", async () => {
  const { blockchain, entries, apiGateway } = setup();
  const payload = validPayload();

  const response = await apiGateway.handlePostTransactionRoute({
    body: { payload },
  });
  assert.equal(response.statusCode, 201);
  assert.equal(blockchain.pendingEntries.length, 1);
  assert.equal(entries.length, 1);
  assert.equal(blockchain.pendingEntries[0].id, payload.id);

  const commit = await apiGateway.handleCommitBlocksRoute();
  assert.equal(commit.statusCode, 200);
  assert.equal(blockchain.chain.length, 2);
  assert.equal(blockchain.pendingEntries.length, 0);

  const latestBlock = blockchain.chain.at(-1);
  const matching = latestBlock.txData.filter((tx) => tx.id === payload.id);
  assert.equal(matching.length, 1);
  assert.deepEqual(matching[0], {
    ...payload,
    account: undefined,
    bank: undefined,
    currency: undefined,
  });
  assert.equal(latestBlock.hash, latestBlock.calculateHash());
  assert.equal(latestBlock.previousHash, blockchain.chain[0].hash);
  assert.equal(blockchain.verifyChainIntegrity(), true);
});

test("rejects malformed payloads without mutating either transaction store", async (t) => {
  const invalidPayloads = [
    ["null payload", null],
    ["empty payload", {}],
    ["missing id", validPayload({ id: undefined })],
    ["missing date", validPayload({ date: undefined })],
    ["missing amount", validPayload({ amount: undefined })],
    ["string amount", validPayload({ amount: "100" })],
    ["NaN amount", validPayload({ amount: Number.NaN })],
    ["negative fee", validPayload({ fee: -1 })],
    ["infinite fee", validPayload({ fee: Infinity })],
  ];

  for (const [scenario, payload] of invalidPayloads) {
    await t.test(scenario, async () => {
      const { blockchain, entries, apiGateway } = setup();
      const response = await apiGateway.handlePostTransactionRoute({
        body: { payload },
      });

      assert.equal(response.statusCode, 400);
      assert.equal(blockchain.pendingEntries.length, 0);
      assert.equal(entries.length, 0);
    });
  }
});

test("rejects an invalid validation script without staging the transaction", async () => {
  const { blockchain, entries, apiGateway } = setup();
  const response = await apiGateway.handlePostTransactionRoute({
    body: {
      payload: validPayload(),
      bytecodeScript: [OPCODES.OP_PUSH, 0, OPCODES.OP_HALT],
    },
  });

  assert.equal(response.statusCode, 400);
  assert.equal(blockchain.pendingEntries.length, 0);
  assert.equal(entries.length, 0);
});

test("rejects duplicate identifiers from pending and committed transactions", async () => {
  const { blockchain, entries, apiGateway } = setup();
  const payload = validPayload();

  assert.equal(
    (await apiGateway.handlePostTransactionRoute({ body: { payload } }))
      .statusCode,
    201,
  );
  const duplicatePending = await apiGateway.handlePostTransactionRoute({
    body: { payload },
  });
  assert.equal(duplicatePending.statusCode, 409);

  await apiGateway.handleCommitBlocksRoute();
  const duplicateCommitted = await apiGateway.handlePostTransactionRoute({
    body: { payload },
  });
  assert.equal(duplicateCommitted.statusCode, 409);
  assert.equal(blockchain.pendingEntries.length, 0);
  assert.equal(entries.length, 1);
});

test("rejects direct invalid and duplicate pending appends", () => {
  const { blockchain } = setup();

  assert.throws(
    () => blockchain.appendPendingEntry(validPayload({ amount: -1 })),
    /Amount cannot be negative/,
  );
  assert.equal(blockchain.pendingEntries.length, 0);

  blockchain.appendPendingEntry(validPayload());
  assert.throws(
    () => blockchain.appendPendingEntry(validPayload()),
    /Duplicate transaction identifier/,
  );
  assert.equal(blockchain.pendingEntries.length, 1);
});

test("detects committed duplicates when the gateway entry list is empty", async () => {
  const blockchain = new Blockchain();
  blockchain.appendPendingEntry(validPayload());
  blockchain.commitPendingEntries();

  const apiGateway = new ApiGateway(blockchain, []);
  const response = await apiGateway.handlePostTransactionRoute({
    body: { payload: validPayload() },
  });

  assert.equal(response.statusCode, 409);
  assert.equal(blockchain.pendingEntries.length, 0);
});

test("rejects empty commits", async () => {
  const { apiGateway } = setup();
  assert.equal((await apiGateway.handleCommitBlocksRoute()).statusCode, 422);
});

test("detects block tampering and broken previous-hash linkage", async () => {
  const { blockchain, apiGateway } = setup();
  await apiGateway.handlePostTransactionRoute({
    body: { payload: validPayload() },
  });
  await apiGateway.handleCommitBlocksRoute();

  const block = blockchain.chain[1];
  const originalAmount = block.txData[0].amount;
  block.txData[0].amount = 999999;
  assert.equal(blockchain.verifyChainIntegrity(), false);
  block.txData[0].amount = originalAmount;
  block.hash = block.calculateHash();
  assert.equal(blockchain.verifyChainIntegrity(), true);

  const originalPreviousHash = block.previousHash;
  block.previousHash = "corrupted-link";
  assert.equal(blockchain.verifyChainIntegrity(), false);
  block.previousHash = originalPreviousHash;
  assert.equal(blockchain.verifyChainIntegrity(), true);
});

test("bytecode execution reports underflow and rejects unknown opcodes", () => {
  assert.equal(
    ScriptBytecodeEngine.execute([OPCODES.OP_ADD, OPCODES.OP_HALT]).success,
    false,
  );
  assert.throws(
    () => ScriptBytecodeEngine.execute([0xfe, OPCODES.OP_HALT]),
    /Unknown opcode/,
  );
});

test("bytecode execution enforces its instruction ceiling", () => {
  const oversizedProgram = [];
  for (let i = 0; i < 10_001; i += 1) {
    oversizedProgram.push(OPCODES.OP_PUSH, 1);
  }
  assert.throws(
    () => ScriptBytecodeEngine.execute(oversizedProgram),
    /Safety ceiling/,
  );
});
