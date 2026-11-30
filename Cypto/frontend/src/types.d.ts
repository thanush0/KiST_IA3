declare module "snarkjs" {
  export interface Groth16Proof {
    pi_a: string[];
    pi_b: string[][];
    pi_c: string[];
    protocol: string;
    curve: string;
  }
  export const groth16: {
    fullProve(
      input: Record<string, unknown>,
      wasm: string | Uint8Array,
      zkey: string | Uint8Array,
    ): Promise<{ proof: Groth16Proof; publicSignals: string[] }>;
  };
}

declare module "*/zk/merkle.mjs" {
  type Hash2 = (a: bigint, b: bigint) => bigint;
  export function merkleRoot(leaves: bigint[], depth: number, hash2: Hash2): bigint;
  export function merkleProof(
    leaves: bigint[],
    index: number,
    depth: number,
    hash2: Hash2,
  ): { root: bigint; pathElements: bigint[]; pathIndices: number[] };
}
