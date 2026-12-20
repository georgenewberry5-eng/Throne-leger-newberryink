"use strict";

const { createHash } = require("node:crypto");

const OPCODES = Object.freeze({
  OP_PUSH: 0x01,
  OP_ADD: 0x02,
  OP_HALT: 0xff,
});

const MAX_INSTRUCTIONS = 10_000;
const TRANSACTION_FIELDS = [
  "id",
  "date",
  "category",
  "type",
  "description",
  "amount",
  "fee",
  "account",
  "bank",
  "currency",
];

function validateTransactionPayload(payload) {
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) {
    return "Payload must be an object.";
  }

  for (const field of ["id", "date", "category", "type"]) {
    if (
      payload[field] === undefined ||
      payload[field] === null ||
      payload[field] === ""
    ) {
      return `Missing required field: ${field}`;
    }
  }

  if (typeof payload.amount !== "number" || !Number.isFinite(payload.amount)) {
    return "Amount must be a finite number.";
  }
  if (typeof payload.fee !== "number" || !Number.isFinite(payload.fee)) {
    return "Fee must be a finite number.";
  }
  if (payload.amount < 0) {
    return "Amount cannot be negative.";
  }
  if (payload.fee < 0) {
    return "Fee cannot be negative.";
  }

  return null;
}

class ScriptBytecodeEngine {
  static execute(program) {
    if (!Array.isArray(program)) {
      throw new TypeError("Bytecode program must be an array.");
    }

    const stack = [];
    let instructionCount = 0;

    for (let i = 0; i < program.length; i += 1) {
      instructionCount += 1;
      if (instructionCount > MAX_INSTRUCTIONS) {
        throw new Error("Safety ceiling exceeded.");
      }

      const opcode = program[i];
      if (opcode === OPCODES.OP_PUSH) {
        if (i + 1 >= program.length) {
          return { success: false, error: "PUSH requires an operand." };
        }
        stack.push(program[++i]);
      } else if (opcode === OPCODES.OP_ADD) {
        if (stack.length < 2) {
          return { success: false, error: "Stack underflow: ADD requires two operands." };
        }
        const right = stack.pop();
        const left = stack.pop();
        if (typeof left !== "number" || typeof right !== "number") {
          return { success: false, error: "ADD operands must be numbers." };
        }
        stack.push(left + right);
      } else if (opcode === OPCODES.OP_HALT) {
        return { success: stack.length > 0 && Boolean(stack.pop()) };
      } else {
        throw new Error(`Unknown opcode: ${opcode}`);
      }
    }

    return { success: false, error: "Program did not halt." };
  }
}

function normalizeTransaction(payload) {
  return Object.fromEntries(
    TRANSACTION_FIELDS.map((field) => [field, payload[field]]),
  );
}

function calculateHash(value) {
  return createHash("sha256").update(JSON.stringify(value)).digest("hex");
}

class Block {
  constructor(index, previousHash, txData, timestamp = Date.now()) {
    this.index = index;
    this.timestamp = timestamp;
    this.txData = txData;
    this.previousHash = previousHash;
    this.hash = this.calculateHash();
  }

  calculateHash() {
    return calculateHash({
      index: this.index,
      timestamp: this.timestamp,
      txData: this.txData,
      previousHash: this.previousHash,
    });
  }
}

class Blockchain {
  constructor() {
    this.pendingEntries = [];
    this.chain = [new Block(0, "0", [])];
  }

  hasTransactionId(id) {
    if (this.pendingEntries.some((entry) => entry.id === id)) {
      return true;
    }

    return this.chain.some((block) =>
      block.txData.some((entry) => entry.id === id),
    );
  }

  appendPendingEntry(payload) {
    const validationError = validateTransactionPayload(payload);
    if (validationError) {
      throw new Error(validationError);
    }

    const transaction = normalizeTransaction(payload);
    if (this.hasTransactionId(transaction.id)) {
      throw new Error("Duplicate transaction identifier.");
    }

    this.pendingEntries.push(transaction);
    return transaction;
  }

  commitPendingEntries() {
    if (this.pendingEntries.length === 0) {
      return null;
    }

    const previousBlock = this.chain[this.chain.length - 1];
    const block = new Block(
      previousBlock.index + 1,
      previousBlock.hash,
      this.pendingEntries,
    );
    this.chain.push(block);
    this.pendingEntries = [];
    return block;
  }

  verifyChainIntegrity() {
    for (let i = 0; i < this.chain.length; i += 1) {
      const block = this.chain[i];
      if (block.hash !== block.calculateHash()) {
        return false;
      }
      if (i > 0 && block.previousHash !== this.chain[i - 1].hash) {
        return false;
      }
    }
    return true;
  }
}

class ApiGateway {
  constructor(blockchain, entries = []) {
    this.blockchain = blockchain;
    this.entries = entries;
  }

  async handlePostTransactionRoute(mockRequest) {
    const body = mockRequest?.body ?? {};
    const { payload, bytecodeScript } = body;

    const validationError = validateTransactionPayload(payload);
    if (validationError) {
      return { statusCode: 400, data: { error: validationError } };
    }

    if (
      this.entries.some((entry) => entry.id === payload.id) ||
      this.blockchain.hasTransactionId(payload.id)
    ) {
      return {
        statusCode: 409,
        data: { error: "Duplicate transaction identifier." },
      };
    }

    if (bytecodeScript !== undefined) {
      try {
        const result = ScriptBytecodeEngine.execute(bytecodeScript);
        if (!result.success) {
          return {
            statusCode: 400,
            data: { error: result.error ?? "Script validation failed." },
          };
        }
      } catch (error) {
        return { statusCode: 400, data: { error: error.message } };
      }
    }

    const transaction = normalizeTransaction(payload);
    this.blockchain.appendPendingEntry(transaction);
    this.entries.push(transaction);

    return { statusCode: 201, data: { status: "SUCCESS" } };
  }

  async handleCommitBlocksRoute() {
    const block = this.blockchain.commitPendingEntries();
    if (!block) {
      return { statusCode: 422, data: { error: "No pending transactions." } };
    }
    return { statusCode: 200, data: { status: "SUCCESS", block } };
  }
}

module.exports = {
  ApiGateway,
  Block,
  Blockchain,
  OPCODES,
  ScriptBytecodeEngine,
  validateTransactionPayload,
};
