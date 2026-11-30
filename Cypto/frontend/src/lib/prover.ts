// Builds a zero-knowledge presentation entirely in the browser.
import { poseidon2 } from "poseidon-lite";
import { merkleProof } from "../../../zk/merkle.mjs";
import type { Groth16Proof } from "snarkjs";
import type { Challenge, DeclineReason, WalletCredential } from "./types";

export const TREE_DEPTH = 16;

const hash2 = (a: bigint, b: bigint) => poseidon2([a, b]);

export interface Unmet {
  /** Generic code a wallet may report to the requester (it reveals no attribute value). */
  code: DeclineReason;
  /** Detailed text for the student only. */
  message: string;
}

/** Why a credential cannot satisfy a challenge, or null if it can. */
export function unmetProblem(credential: WalletCredential, challenge: Challenge): Unmet | null {
  if (credential.status !== "active") {
    return { code: "credential_revoked", message: "This credential has been revoked." };
  }
  if (BigInt(credential.expiry) <= BigInt(challenge.current_time)) {
    return { code: "credential_expired", message: "This credential has expired." };
  }
  for (let i = 0; i < credential.attr_values.length; i++) {
    const value = BigInt(credential.attr_values[i]);
    if (value < BigInt(challenge.lower[i]) || value > BigInt(challenge.upper[i])) {
      const label = credential.schema.fields[i]?.label ?? `attribute ${i + 1}`;
      return {
        code: "conditions_not_met",
        message: `Your "${label}" does not meet this request's conditions.`,
      };
    }
  }
  return null;
}

/** Why a credential cannot satisfy a challenge, or null if it can. */
export function unmetReason(credential: WalletCredential, challenge: Challenge): string | null {
  return unmetProblem(credential, challenge)?.message ?? null;
}

export function buildCircuitInput(
  credential: WalletCredential,
  holderSecret: string,
  challenge: Challenge,
  leaves: string[],
) {
  const path = merkleProof(leaves.map(BigInt), credential.leaf_index, TREE_DEPTH, hash2);
  if (path.root.toString() !== challenge.root) {
    throw new Error("The issuer's registry changed while preparing the proof. Please try again.");
  }
  return {
    issuerAx: challenge.issuer.pubkey.ax,
    issuerAy: challenge.issuer.pubkey.ay,
    schemaId: challenge.schema_hash,
    root: challenge.root,
    currentTime: challenge.current_time,
    lower: challenge.lower,
    upper: challenge.upper,
    scope: challenge.scope,
    challenge: challenge.challenge,
    holderSecret,
    attrs: credential.attr_values,
    expiry: String(credential.expiry),
    salt: credential.salt,
    sigR8x: credential.signature.r8x,
    sigR8y: credential.signature.r8y,
    sigS: credential.signature.s,
    pathElements: path.pathElements.map(String),
    pathIndices: path.pathIndices,
  };
}

export async function generateProof(
  credential: WalletCredential,
  holderSecret: string,
  challenge: Challenge,
  leaves: string[],
): Promise<{ proof: Groth16Proof; publicSignals: string[] }> {
  const input = buildCircuitInput(credential, holderSecret, challenge, leaves);
  const { groth16 } = await import("snarkjs");
  try {
    return await groth16.fullProve(input, "/zk/proofpass.wasm", "/zk/proofpass.zkey");
  } catch (err) {
    if (String(err).includes("Assert Failed")) {
      throw new Error(
        "This credential cannot satisfy the request (it may be revoked or belong to another wallet).",
      );
    }
    throw err;
  }
}
