import { poseidon2 } from "poseidon-lite";
import { describe, expect, it } from "vitest";
import { merkleRoot } from "../../../zk/merkle.mjs";
import { TREE_DEPTH, buildCircuitInput, unmetProblem, unmetReason } from "./prover";
import type { Challenge, WalletCredential } from "./types";

const hash2 = (a: bigint, b: bigint) => poseidon2([a, b]);
const MAX = "18446744073709551615";
const NOW = 1_800_000_000;

function credential(overrides: Partial<WalletCredential> = {}): WalletCredential {
  return {
    id: "cred-1",
    status: "active",
    issuer: { id: "iss", name: "Issuer", description: "", website: "", pubkey: { ax: "1", ay: "2" } },
    schema: {
      id: "sch",
      name: "Student",
      description: "",
      schema_hash: "99",
      created_at: "2026-01-01T00:00:00Z",
      fields: [
        { name: "age", label: "Age", type: "number" },
        { name: "member", label: "Member", type: "boolean" },
      ],
    },
    attributes: { age: 30, member: true },
    attr_values: ["30", "1", "0", "0"],
    expiry: NOW + 1000,
    expires_at: NOW + 1000,
    salt: "7",
    signature: { r8x: "3", r8y: "4", s: "5" },
    leaf_index: 2,
    claimed_at: null,
    revoked_at: null,
    revocation_reason: null,
    ...overrides,
  };
}

function challenge(overrides: Partial<Challenge> = {}): Challenge {
  return {
    challenge: "555",
    current_time: String(NOW),
    lower: ["0", "0", "0", "0"],
    upper: [MAX, MAX, MAX, MAX],
    scope: "888",
    schema_hash: "99",
    issuer: { id: "iss", name: "Issuer", description: "", website: "", pubkey: { ax: "1", ay: "2" } },
    root: "0",
    expires_at: "2027-01-01T00:00:00Z",
    ...overrides,
  };
}

describe("unmetReason", () => {
  it("accepts a credential inside every range", () => {
    expect(unmetReason(credential(), challenge())).toBeNull();
    expect(
      unmetReason(credential(), challenge({ lower: ["18", "1", "0", "0"], upper: [MAX, "1", MAX, MAX] })),
    ).toBeNull();
  });

  it("rejects revoked credentials", () => {
    expect(unmetReason(credential({ status: "revoked" }), challenge())).toMatch(/revoked/i);
  });

  it("rejects expired credentials, including at the exact expiry second", () => {
    expect(unmetReason(credential({ expiry: NOW - 1 }), challenge())).toMatch(/expired/i);
    expect(unmetReason(credential({ expiry: NOW }), challenge())).toMatch(/expired/i);
  });

  it("names the attribute that is out of range", () => {
    const reason = unmetReason(credential(), challenge({ lower: ["31", "0", "0", "0"] }));
    expect(reason).toContain("Age");
    expect(unmetReason(credential(), challenge({ upper: ["29", MAX, MAX, MAX] }))).toContain("Age");
  });

  it("treats range bounds as inclusive", () => {
    expect(unmetReason(credential(), challenge({ lower: ["30", "0", "0", "0"] }))).toBeNull();
    expect(unmetReason(credential(), challenge({ upper: ["30", MAX, MAX, MAX] }))).toBeNull();
  });
});

describe("buildCircuitInput", () => {
  const leaves = [11n, 22n, 33n, 44n];
  const root = merkleRoot(leaves, TREE_DEPTH, hash2).toString();

  it("assembles the circuit's private and public inputs", () => {
    const input = buildCircuitInput(credential({ leaf_index: 2 }), "123456", challenge({ root }), leaves.map(String));
    expect(input.holderSecret).toBe("123456");
    expect(input.attrs).toEqual(["30", "1", "0", "0"]);
    expect(input.root).toBe(root);
    expect(input.schemaId).toBe("99");
    expect(input.challenge).toBe("555");
    expect(input.scope).toBe("888");
    expect(input.issuerAx).toBe("1");
    expect(input.sigS).toBe("5");
    expect(input.pathElements).toHaveLength(TREE_DEPTH);
    expect(input.pathIndices).toHaveLength(TREE_DEPTH);
  });

  it("produces a path that hashes back to the registry root", () => {
    const input = buildCircuitInput(credential({ leaf_index: 2 }), "1", challenge({ root }), leaves.map(String));
    let node = leaves[2];
    input.pathElements.forEach((sibling, level) => {
      node = input.pathIndices[level] === 0 ? hash2(node, BigInt(sibling)) : hash2(BigInt(sibling), node);
    });
    expect(node.toString()).toBe(root);
  });

  it("refuses to prove against a stale registry root", () => {
    expect(() =>
      buildCircuitInput(credential(), "1", challenge({ root: "12345" }), leaves.map(String)),
    ).toThrow(/registry changed/i);
  });
});

describe("unmetProblem", () => {
  const challenge = {
    challenge: "1",
    current_time: String(NOW),
    lower: ["0", "0", "0", "0"],
    upper: [MAX, MAX, MAX, MAX],
    scope: "1",
    schema_hash: "99",
    issuer: { id: "iss", name: "I", description: "", website: "", pubkey: { ax: "1", ay: "2" } },
    root: "1",
    expires_at: "2027-01-01T00:00:00Z",
  } satisfies Challenge;

  it("returns a generic code next to the student-only message", () => {
    expect(unmetProblem(credential(), challenge)).toBeNull();
    expect(unmetProblem(credential({ status: "revoked" }), challenge)?.code).toBe(
      "credential_revoked",
    );
    expect(unmetProblem(credential({ expiry: NOW - 1 }), challenge)?.code).toBe(
      "credential_expired",
    );
    const strict = { ...challenge, lower: ["31", "0", "0", "0"] };
    const unmet = unmetProblem(credential(), strict);
    expect(unmet?.code).toBe("conditions_not_met");
    // the detailed message may name the field; the code never carries a value
    expect(unmet?.code).not.toMatch(/30|31/);
  });
});
