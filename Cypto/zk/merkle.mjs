// Fixed-depth Poseidon Merkle tree used as each issuer's credential registry.
// Empty (and revoked) leaves are 0. `hash2` is injected so the same code runs
// on circomlibjs (backend worker / tests) and poseidon-lite (browser).

const MAX_DEPTH = 32;

function checkDepth(leafCount, depth) {
  if (!Number.isInteger(depth) || depth < 1 || depth > MAX_DEPTH) {
    throw new Error("invalid tree depth");
  }
  if (leafCount > 2 ** depth) throw new Error("too many leaves for tree depth");
}

// All levels of the tree, each stored sparsely as Map<index, value>.
function buildLevels(leaves, depth, hash2) {
  checkDepth(leaves.length, depth);
  const zeros = [0n];
  for (let i = 0; i < depth; i++) zeros.push(hash2(zeros[i], zeros[i]));

  let level = new Map();
  leaves.forEach((leaf, i) => {
    if (leaf !== 0n) level.set(i, leaf);
  });
  const levels = [level];
  for (let d = 0; d < depth; d++) {
    const next = new Map();
    for (const index of level.keys()) {
      const parent = index >> 1;
      if (next.has(parent)) continue;
      const left = level.get(parent * 2) ?? zeros[d];
      const right = level.get(parent * 2 + 1) ?? zeros[d];
      next.set(parent, hash2(left, right));
    }
    level = next;
    levels.push(level);
  }
  return { levels, zeros };
}

export function merkleRoot(leaves, depth, hash2) {
  const { levels, zeros } = buildLevels(leaves, depth, hash2);
  return levels[depth].get(0) ?? zeros[depth];
}

// Authentication path for the leaf at `index`.
export function merkleProof(leaves, index, depth, hash2) {
  if (!Number.isInteger(index) || index < 0 || index >= leaves.length) {
    throw new Error("leaf index out of range");
  }
  const { levels, zeros } = buildLevels(leaves, depth, hash2);
  const pathElements = [];
  const pathIndices = [];
  let cursor = index;
  for (let d = 0; d < depth; d++) {
    pathIndices.push(cursor & 1);
    pathElements.push(levels[d].get(cursor ^ 1) ?? zeros[d]);
    cursor >>= 1;
  }
  return { root: levels[depth].get(0) ?? zeros[depth], pathElements, pathIndices };
}
