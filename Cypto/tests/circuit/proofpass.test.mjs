// End-to-end tests of the compiled circuit: real Groth16 proofs, real EdDSA
// signatures. Run `npm run build:circuit` first so build/ contains the artifacts.
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { after, before, describe, it } from "node:test";
import { fileURLToPath } from "node:url";
import { buildEddsa, buildPoseidon } from "circomlibjs";
import * as snarkjs from "snarkjs";
import { merkleProof } from "../../zk/merkle.mjs";

const build = (name) => fileURLToPath(new URL(`../../build/${name}`, import.meta.url));
const WASM = build("proofpass.wasm");
const ZKEY = build("proofpass.zkey");
const VKEY = build("verification_key.json");

const DEPTH = 16;
const MAX = (1n << 64n) - 1n;
const NOW = 1_800_000_000n;

let eddsa;
let poseidon;
let F;
let vkey;

const H = (inputs) => F.toObject(poseidon(inputs));
const hash2 = (a, b) => H([a, b]);

/** Issues a credential and returns everything a holder needs to prove it. */
function issue({ attrs = [30n, 1n, 0n, 0n], expiry = NOW + 1000n, holderSecret = 1234567n } = {}) {
  const issuerKey = Buffer.alloc(32, 7);
  const [ax, ay] = eddsa.prv2pub(issuerKey);
  const schemaId = 424242n;
  const salt = 98765n;
  const credHash = H([schemaId, H([holderSecret]), ...attrs, expiry, salt]);
  const sig = eddsa.signPoseidon(issuerKey, F.e(credHash));
  return {
    issuerKey,
    ax: F.toObject(ax),
    ay: F.toObject(ay),
    schemaId,
    salt,
    expiry,
    attrs,
    holderSecret,
    credHash,
    sig: { r8x: F.toObject(sig.R8[0]), r8y: F.toObject(sig.R8[1]), s: sig.S },
  };
}

/** Circuit input for `cred` sitting at `index` of a registry with `leaves`. */
function inputFor(cred, leaves, index, overrides = {}) {
  const path = merkleProof(leaves, index, DEPTH, hash2);
  return {
    issuerAx: cred.ax,
    issuerAy: cred.ay,
    schemaId: cred.schemaId,
    root: path.root,
    currentTime: NOW,
    lower: [0n, 0n, 0n, 0n],
    upper: [MAX, MAX, MAX, MAX],
    scope: 777n,
    challenge: 31337n,
    holderSecret: cred.holderSecret,
    attrs: cred.attrs,
    expiry: cred.expiry,
    salt: cred.salt,
    sigR8x: cred.sig.r8x,
    sigR8y: cred.sig.r8y,
    sigS: cred.sig.s,
    pathElements: path.pathElements,
    pathIndices: path.pathIndices,
    ...overrides,
  };
}

/** The circuit refuses to build a witness when a constraint is violated. */
const CONSTRAINT_FAILURE = /Assert Failed/;
const rejectsProving = (input) => assert.rejects(prove(input), CONSTRAINT_FAILURE);

const prove = (input) => snarkjs.groth16.fullProve(stringify(input), WASM, ZKEY);
const verify = (publicSignals, proof) => snarkjs.groth16.verify(vkey, publicSignals, proof);

function stringify(value) {
  if (typeof value === "bigint") return value.toString();
  if (Array.isArray(value)) return value.map(stringify);
  if (value && typeof value === "object") {
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, stringify(v)]));
  }
  return value;
}

describe("ProofPass circuit", () => {
  let cred;
  let leaves;

  before(async () => {
    for (const file of [WASM, ZKEY, VKEY]) {
      assert.ok(existsSync(file), `missing ${file} - run "npm run build:circuit"`);
    }
    eddsa = await buildEddsa();
    poseidon = await buildPoseidon();
    F = poseidon.F;
    vkey = JSON.parse(readFileSync(VKEY, "utf8"));
    cred = issue();
    leaves = [11n, 22n, cred.credHash, 44n];
  });

  // snarkjs keeps WASM worker threads alive; release them so the runner can exit.
  after(async () => {
    await globalThis.curve_bn128?.terminate();
  });

  it("proves a valid credential and the proof verifies", async () => {
    const { proof, publicSignals } = await prove(inputFor(cred, leaves, 2));
    assert.equal(publicSignals.length, 17);
    assert.equal(await verify(publicSignals, proof), true);
  });

  it("exposes only the documented public signals and no attribute values", async () => {
    const input = inputFor(cred, leaves, 2);
    const { publicSignals } = await prove(input);
    const [nullifier, challengeBinding, ax, ay, schemaId, root, time, ...rest] = publicSignals.map(BigInt);
    assert.equal(challengeBinding, H([987654321n, input.challenge]));
    assert.equal(nullifier, H([cred.holderSecret, cred.salt, 777n]));
    assert.equal(ax, cred.ax);
    assert.equal(ay, cred.ay);
    assert.equal(schemaId, cred.schemaId);
    assert.equal(root, input.root);
    assert.equal(time, NOW);
    assert.equal(rest.at(-2), 777n);
    assert.equal(rest.at(-1), 31337n);
    // 30 (age) is the only distinctive attribute; it must not appear in any signal.
    assert.ok(!publicSignals.includes("30"));
  });

  it("accepts attributes exactly on the range boundaries", async () => {
    const { proof, publicSignals } = await prove(
      inputFor(cred, leaves, 2, { lower: [30n, 1n, 0n, 0n], upper: [30n, 1n, 0n, 0n] }),
    );
    assert.equal(await verify(publicSignals, proof), true);
  });

  it("rejects an attribute below the lower bound", async () => {
    await rejectsProving(inputFor(cred, leaves, 2, { lower: [31n, 0n, 0n, 0n] }));
  });

  it("rejects an attribute above the upper bound", async () => {
    await rejectsProving(inputFor(cred, leaves, 2, { upper: [29n, MAX, MAX, MAX] }));
  });

  it("rejects an expired credential, including at the expiry instant", async () => {
    const expired = issue({ expiry: NOW - 1n });
    await rejectsProving(inputFor(expired, [expired.credHash], 0));
    const atExpiry = issue({ expiry: NOW });
    await rejectsProving(inputFor(atExpiry, [atExpiry.credHash], 0));
  });

  it("rejects a revoked credential (its registry leaf is zeroed)", async () => {
    const revokedLeaves = [11n, 22n, 0n, 44n];
    await rejectsProving(inputFor(cred, revokedLeaves, 2));
  });

  it("rejects a credential that is not in the registry", async () => {
    const other = issue({ attrs: [31n, 1n, 0n, 0n] });
    await rejectsProving(inputFor(other, leaves, 2));
  });

  it("rejects a holder who does not own the credential", async () => {
    await rejectsProving(inputFor(cred, leaves, 2, { holderSecret: 999n }));
  });

  it("rejects a forged issuer signature", async () => {
    const forgerKey = Buffer.alloc(32, 9);
    const forged = eddsa.signPoseidon(forgerKey, F.e(cred.credHash));
    await rejectsProving(
      inputFor(cred, leaves, 2, {
        sigR8x: F.toObject(forged.R8[0]),
        sigR8y: F.toObject(forged.R8[1]),
        sigS: forged.S,
      }),
    );
  });

  it("rejects a credential signed by a different issuer than the one named", async () => {
    const [bx, by] = eddsa.prv2pub(Buffer.alloc(32, 9));
    await rejectsProving(
      inputFor(cred, leaves, 2, { issuerAx: F.toObject(bx), issuerAy: F.toObject(by) }),
    );
  });

  it("derives a stable nullifier per credential and scope", async () => {
    const a = await prove(inputFor(cred, leaves, 2, { scope: 1n }));
    const b = await prove(inputFor(cred, leaves, 2, { scope: 1n, challenge: 5n }));
    const c = await prove(inputFor(cred, leaves, 2, { scope: 2n }));
    assert.equal(a.publicSignals[0], b.publicSignals[0], "same scope -> same nullifier");
    assert.notEqual(a.publicSignals[0], c.publicSignals[0], "different scope -> different nullifier");
  });

  it("fails verification if any public signal is altered", async () => {
    const { proof, publicSignals } = await prove(inputFor(cred, leaves, 2));
    for (const index of [0, 1, 5, 6, 15, 16]) {
      const tampered = [...publicSignals];
      tampered[index] = (BigInt(tampered[index]) + 1n).toString();
      assert.equal(await verify(tampered, proof), false, `signal ${index}`);
    }
  });

  it("binds a proof to its challenge so it cannot be replayed under another", async () => {
    const { proof, publicSignals } = await prove(inputFor(cred, leaves, 2, { challenge: 100n }));
    const replay = [...publicSignals];
    replay[16] = "101";
    assert.equal(await verify(replay, proof), false);
  });
});
