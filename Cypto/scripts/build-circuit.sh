#!/usr/bin/env bash
# Compiles the ProofPass circuit and runs a Groth16 setup.
#
# Outputs:
#   build/verification_key.json          (used by the backend ZK worker)
#   frontend/public/zk/proofpass.wasm    (witness generator, used in the browser)
#   frontend/public/zk/proofpass.zkey    (proving key, used in the browser)
#
# NOTE: the powers-of-tau and phase-2 contributions made here are a
# single-party DEVELOPMENT ceremony. For a real deployment use a public
# ptau file (e.g. Hermez/PSE) and a multi-party phase-2 ceremony.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

SNARKJS="node $ROOT/node_modules/snarkjs/build/cli.cjs"
BUILD="$ROOT/build"
OUT_PUBLIC="$ROOT/frontend/public/zk"
mkdir -p "$BUILD" "$OUT_PUBLIC"

command -v circom >/dev/null || { echo "circom not found (https://docs.circom.io)"; exit 1; }
[ -d node_modules/circomlib ] || { echo "run 'npm install' first"; exit 1; }

echo "==> compiling circuit"
circom circuits/proofpass.circom --r1cs --wasm --sym -o "$BUILD" -l node_modules

CONSTRAINTS=$($SNARKJS r1cs info "$BUILD/proofpass.r1cs" | sed -n 's/.*# of Constraints: *\([0-9]*\).*/\1/p')
POWER=1
while [ $((1 << POWER)) -lt $((CONSTRAINTS + 1)) ]; do POWER=$((POWER + 1)); done
echo "==> $CONSTRAINTS constraints, using 2^$POWER powers of tau"

PTAU="$BUILD/pot${POWER}_final.ptau"
if [ ! -f "$PTAU" ]; then
  echo "==> generating development powers of tau (this can take a few minutes)"
  $SNARKJS powersoftau new bn128 "$POWER" "$BUILD/pot_0000.ptau"
  $SNARKJS powersoftau contribute "$BUILD/pot_0000.ptau" "$BUILD/pot_0001.ptau" \
    --name="proofpass dev" -e="$(head -c 64 /dev/urandom | base64)"
  $SNARKJS powersoftau prepare phase2 "$BUILD/pot_0001.ptau" "$PTAU"
  rm -f "$BUILD/pot_0000.ptau" "$BUILD/pot_0001.ptau"
fi

echo "==> groth16 setup"
$SNARKJS groth16 setup "$BUILD/proofpass.r1cs" "$PTAU" "$BUILD/proofpass_0000.zkey"
$SNARKJS zkey contribute "$BUILD/proofpass_0000.zkey" "$BUILD/proofpass.zkey" \
  --name="proofpass dev phase2" -e="$(head -c 64 /dev/urandom | base64)"
rm -f "$BUILD/proofpass_0000.zkey"
$SNARKJS zkey export verificationkey "$BUILD/proofpass.zkey" "$BUILD/verification_key.json"
node -e 'const v=JSON.parse(require("node:fs").readFileSync(process.argv[1],"utf8")); if(v.nPublic !== 17) { console.error(`Expected 17 public signals, got ${v.nPublic}`); process.exit(1); }' "$BUILD/verification_key.json"

cp "$BUILD/proofpass_js/proofpass.wasm" "$BUILD/proofpass.wasm"
cp "$BUILD/proofpass.wasm" "$OUT_PUBLIC/proofpass.wasm"
cp "$BUILD/proofpass.zkey" "$OUT_PUBLIC/proofpass.zkey"

echo "==> done"
ls -lh "$BUILD/verification_key.json" "$OUT_PUBLIC"
