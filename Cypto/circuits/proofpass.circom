pragma circom 2.1.6;

include "circomlib/circuits/poseidon.circom";
include "circomlib/circuits/eddsaposeidon.circom";
include "circomlib/circuits/comparators.circom";
include "circomlib/circuits/bitify.circom";

// Recomputes a Poseidon Merkle root from a leaf and its authentication path.
template MerkleRoot(depth) {
    signal input leaf;
    signal input pathElements[depth];
    signal input pathIndices[depth];
    signal output root;

    component hashers[depth];
    signal cur[depth + 1];
    signal left[depth];
    signal right[depth];

    cur[0] <== leaf;
    for (var i = 0; i < depth; i++) {
        // pathIndices[i] must be a bit: 0 => cur is the left child, 1 => right child
        pathIndices[i] * (1 - pathIndices[i]) === 0;
        left[i] <== cur[i] + pathIndices[i] * (pathElements[i] - cur[i]);
        right[i] <== pathElements[i] + pathIndices[i] * (cur[i] - pathElements[i]);

        hashers[i] = Poseidon(2);
        hashers[i].inputs[0] <== left[i];
        hashers[i].inputs[1] <== right[i];
        cur[i + 1] <== hashers[i].out;
    }
    root <== cur[depth];
}

// Enforces lower <= value <= upper where all three fit in `bits` bits.
template InRange(bits) {
    signal input value;
    signal input lower;
    signal input upper;

    component vBits = Num2Bits(bits);
    vBits.in <== value;
    component lBits = Num2Bits(bits);
    lBits.in <== lower;
    component uBits = Num2Bits(bits);
    uBits.in <== upper;

    component geLower = LessEqThan(bits);
    geLower.in[0] <== lower;
    geLower.in[1] <== value;
    geLower.out === 1;

    component leUpper = LessEqThan(bits);
    leUpper.in[0] <== value;
    leUpper.in[1] <== upper;
    leUpper.out === 1;
}

// ProofPass credential presentation.
//
// The prover shows, without revealing the credential itself, that:
//   1. they know a credential (schemaId, holderCommitment, attrs, expiry, salt)
//      signed by the issuer's EdDSA key (issuerAx, issuerAy);
//   2. they know the holder secret the credential is bound to;
//   3. the credential is a live leaf of the issuer's registry tree (not revoked);
//   4. the credential has not expired at `currentTime`;
//   5. every attribute lies inside the verifier's public range [lower, upper];
//   6. `nullifier` is the unique tag of this credential for `scope`.
// `challenge` binds the proof to one verifier-issued nonce (anti-replay).
template ProofPass(nAttrs, depth) {
    // ---- public inputs ----
    signal input issuerAx;
    signal input issuerAy;
    signal input schemaId;
    signal input root;
    signal input currentTime;
    signal input lower[nAttrs];
    signal input upper[nAttrs];
    signal input scope;
    signal input challenge;

    // ---- private inputs ----
    signal input holderSecret;
    signal input attrs[nAttrs];
    signal input expiry;
    signal input salt;
    signal input sigR8x;
    signal input sigR8y;
    signal input sigS;
    signal input pathElements[depth];
    signal input pathIndices[depth];

    // ---- public outputs ----
    signal output nullifier;
    signal output challengeBinding;

    // 2. holder binding
    component commitment = Poseidon(1);
    commitment.inputs[0] <== holderSecret;

    // credential hash
    component credHash = Poseidon(nAttrs + 4);
    credHash.inputs[0] <== schemaId;
    credHash.inputs[1] <== commitment.out;
    for (var i = 0; i < nAttrs; i++) {
        credHash.inputs[2 + i] <== attrs[i];
    }
    credHash.inputs[nAttrs + 2] <== expiry;
    credHash.inputs[nAttrs + 3] <== salt;

    // 1. issuer signature over the credential hash
    component sig = EdDSAPoseidonVerifier();
    sig.enabled <== 1;
    sig.Ax <== issuerAx;
    sig.Ay <== issuerAy;
    sig.R8x <== sigR8x;
    sig.R8y <== sigR8y;
    sig.S <== sigS;
    sig.M <== credHash.out;

    // 3. registry membership (revoked credentials are zeroed out of the tree)
    component tree = MerkleRoot(depth);
    tree.leaf <== credHash.out;
    for (var i = 0; i < depth; i++) {
        tree.pathElements[i] <== pathElements[i];
        tree.pathIndices[i] <== pathIndices[i];
    }
    tree.root === root;

    // 4. not expired: currentTime < expiry
    component timeBits = Num2Bits(64);
    timeBits.in <== currentTime;
    component expiryBits = Num2Bits(64);
    expiryBits.in <== expiry;
    component notExpired = LessThan(64);
    notExpired.in[0] <== currentTime;
    notExpired.in[1] <== expiry;
    notExpired.out === 1;

    // 5. attribute predicates
    component ranges[nAttrs];
    for (var i = 0; i < nAttrs; i++) {
        ranges[i] = InRange(64);
        ranges[i].value <== attrs[i];
        ranges[i].lower <== lower[i];
        ranges[i].upper <== upper[i];
    }

    // 6. nullifier
    component nul = Poseidon(3);
    nul.inputs[0] <== holderSecret;
    nul.inputs[1] <== salt;
    nul.inputs[2] <== scope;
    nullifier <== nul.out;

    // Domain-separated public commitment: changing the challenge changes a
    // constrained public output, so a proof cannot be replayed for another nonce.
    component challengeHash = Poseidon(2);
    challengeHash.inputs[0] <== 987654321;
    challengeHash.inputs[1] <== challenge;
    challengeBinding <== challengeHash.out;
}

component main {public [issuerAx, issuerAy, schemaId, root, currentTime, lower, upper, scope, challenge]} = ProofPass(4, 16);
