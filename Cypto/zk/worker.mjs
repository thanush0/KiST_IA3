// ProofPass ZK worker.
//
// A long-lived helper process spawned by the backend. It speaks newline
// delimited JSON over stdin/stdout:
//   request : {"id": 1, "op": "sign", "params": {...}}
//   response: {"id": 1, "ok": true, "result": {...}} | {"id": 1, "ok": false, "error": "..."}
//
// It owns everything that must match the circuit bit-for-bit: Poseidon,
// Baby Jubjub EdDSA, the registry Merkle tree, and Groth16 verification.
import { createInterface } from "node:readline";
import { readFileSync } from "node:fs";
import { randomBytes } from "node:crypto";
import { buildEddsa, buildPoseidon } from "circomlibjs";
import * as snarkjs from "snarkjs";
import { merkleRoot } from "./merkle.mjs";

const vkeyPath = process.argv[2];
if (!vkeyPath) {
  process.stderr.write("usage: node worker.mjs <verification_key.json>\n");
  process.exit(2);
}

// Anything a dependency prints must never corrupt the protocol stream.
console.log = (...args) => process.stderr.write(args.join(" ") + "\n");

const vkey = JSON.parse(readFileSync(vkeyPath, "utf8"));
const eddsa = await buildEddsa();
const poseidon = await buildPoseidon();
const F = poseidon.F;

const FIELD_SIZE = 21888242871839275222246405745257275088548364400416034343698204186575808495617n;

function toField(value) {
  if (typeof value !== "string" || !/^[0-9]{1,78}$/.test(value)) {
    throw new Error("field elements must be decimal strings");
  }
  const n = BigInt(value);
  if (n >= FIELD_SIZE) throw new Error("field element out of range");
  return n;
}

function hash(inputs) {
  return F.toObject(poseidon(inputs));
}

function privateKey(hex) {
  if (typeof hex !== "string" || !/^[0-9a-f]{64}$/.test(hex)) {
    throw new Error("private key must be 32 bytes of hex");
  }
  return Buffer.from(hex, "hex");
}

function publicKey(prv) {
  const [ax, ay] = eddsa.prv2pub(prv);
  return { ax: F.toObject(ax).toString(), ay: F.toObject(ay).toString() };
}

const ops = {
  ping: () => ({ pong: true, nPublic: vkey.nPublic }),

  keygen: () => {
    const prv = randomBytes(32);
    return { privateKey: prv.toString("hex"), ...publicKey(prv) };
  },

  pubkey: ({ privateKey: hex }) => publicKey(privateKey(hex)),

  poseidon: ({ inputs }) => {
    if (!Array.isArray(inputs) || inputs.length < 1 || inputs.length > 16) {
      throw new Error("poseidon takes 1..16 inputs");
    }
    return { hash: hash(inputs.map(toField)).toString() };
  },

  sign: ({ privateKey: hex, message }) => {
    const sig = eddsa.signPoseidon(privateKey(hex), F.e(toField(message)));
    return {
      r8x: F.toObject(sig.R8[0]).toString(),
      r8y: F.toObject(sig.R8[1]).toString(),
      s: sig.S.toString(),
    };
  },

  merkleRoot: ({ leaves, depth }) => {
    if (!Array.isArray(leaves)) throw new Error("leaves must be an array");
    return { root: merkleRoot(leaves.map(toField), depth, (a, b) => hash([a, b])).toString() };
  },

  verify: async ({ publicSignals, proof }) => {
    if (!Array.isArray(publicSignals) || publicSignals.length !== vkey.nPublic) {
      return { valid: false };
    }
    publicSignals.forEach(toField);
    try {
      return { valid: (await snarkjs.groth16.verify(vkey, publicSignals, proof)) === true };
    } catch {
      return { valid: false };
    }
  },
};

const rl = createInterface({ input: process.stdin, crlfDelay: Infinity });
for await (const line of rl) {
  if (!line.trim()) continue;
  let id = null;
  let reply;
  try {
    const msg = JSON.parse(line);
    id = msg.id ?? null;
    const op = Object.hasOwn(ops, msg.op) ? ops[msg.op] : null;
    if (!op) throw new Error(`unknown op: ${msg.op}`);
    reply = { id, ok: true, result: await op(msg.params ?? {}) };
  } catch (err) {
    reply = { id, ok: false, error: String(err?.message ?? err) };
  }
  process.stdout.write(JSON.stringify(reply) + "\n");
}
process.exit(0);
