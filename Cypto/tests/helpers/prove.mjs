// Test helper: plays the holder's browser. Reads a JSON job on stdin and
// prints {proof, publicSignals}. Mirrors frontend/src/lib/prover.ts.
//
// job = { credential, holderSecret, challenge, leaves, wasm, zkey, overrides? }
import { buildPoseidon } from "circomlibjs";
import * as snarkjs from "snarkjs";
import { merkleProof } from "../../zk/merkle.mjs";

const chunks = [];
for await (const chunk of process.stdin) chunks.push(chunk);
const job = JSON.parse(Buffer.concat(chunks).toString("utf8"));

const poseidon = await buildPoseidon();
const hash2 = (a, b) => poseidon.F.toObject(poseidon([a, b]));

const { credential, challenge } = job;
const path = merkleProof(job.leaves.map(BigInt), credential.leaf_index, 16, hash2);

const input = {
  issuerAx: challenge.issuer.pubkey.ax,
  issuerAy: challenge.issuer.pubkey.ay,
  schemaId: challenge.schema_hash,
  root: path.root.toString(),
  currentTime: challenge.current_time,
  lower: challenge.lower,
  upper: challenge.upper,
  scope: challenge.scope,
  challenge: challenge.challenge,
  holderSecret: job.holderSecret,
  attrs: credential.attr_values,
  expiry: String(credential.expiry),
  salt: credential.salt,
  sigR8x: credential.signature.r8x,
  sigR8y: credential.signature.r8y,
  sigS: credential.signature.s,
  pathElements: path.pathElements.map(String),
  pathIndices: path.pathIndices,
  ...(job.overrides ?? {}),
};

try {
  const { proof, publicSignals } = await snarkjs.groth16.fullProve(input, job.wasm, job.zkey);
  process.stdout.write(JSON.stringify({ ok: true, proof, publicSignals }));
} catch (err) {
  process.stdout.write(JSON.stringify({ ok: false, error: String(err?.message ?? err) }));
}
process.exit(0);
