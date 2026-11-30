# ProofPass v1.0.0 – Known Limitations

While ProofPass implements robust cryptographic and architectural controls, several known limitations should be noted for academic and technical evaluation:

1. **Circuit Audience Binding:**  
   The Circom circuit does not take merchant public keys or audience identifiers directly as input signals. Proof binding to a specific merchant relies instead on the server-issued per-rule scope, the per-check cryptographic nonce, and the wallet displaying the merchant's business name to the student. While sufficient to prevent cross-merchant replay, it is not enforced purely mathematically inside the circuit.

2. **Credential Expiry Timing:**  
   Credential expiration (`currentTime < expiry`) is evaluated against the check's creation timestamp rather than real-time proof submission. Consequently, a credential can be successfully accepted up to the check's validity TTL window (default 10 minutes) after its actual expiration date.

3. **Linkable Nullifiers:**  
   Nullifiers are derived as `Poseidon(holderSecret, salt, scope)`. Because the scope is constant per verification rule, multiple checks against the same rule produce the same nullifier, allowing a merchant to link checks coming from the same credential holder across time.

4. **Credential Sharing:**  
   The application relies on student authentication and email verification during claim-time. Once claimed, anyone holding the browser vault secret and credential can generate proofs. True hardware-bound secure element attestation is outside the scope of this project.

5. **In-Memory Rate Limiting:**  
   The rate-limiting middleware operates in-memory per process. In a multi-replica clustered production deployment, rate limits are not shared across workers unless backed by Redis.


6. **Development trusted setup:** The included circuit setup script performs a single-party development ceremony. This is not suitable for production trust assumptions; use a publicly verifiable multi-party phase-2 ceremony.
7. **Generated ZK artifacts:** This uploaded archive includes `.wasm`, `.zkey`, and verification-key files. The verification-key metadata reports 17 public signals, the symbol file contains `main.challengeBinding`, and backend/browser copies of the WASM and ZKey have matching SHA-256 hashes. These are static consistency indicators only; a circuit rebuild, a proof-generation/verification run and an independent cryptographic review have not been performed in this environment.
8. **Operational validation:** The repository now contains a Dockerfile and browser smoke-test setup, but a complete production Docker build and Playwright run still need to be executed in an environment with PostgreSQL, npm dependencies, Circom, and browser binaries installed.


## Circuit source changes and artifact validation

The circuit source constrains a domain-separated Poseidon commitment to the verifier challenge as a public output, yielding 17 public signals. In the supplied archive, the verification key metadata declares 17 public signals and `build/proofpass.sym` contains `main.challengeBinding`; the `build/` and `frontend/public/zk/` WASM and ZKey copies have identical hashes. This does not prove that the proving key was generated from the exact current R1CS, nor does it replace running `npm run build:circuit`, generating a proof and verifying it against the backend. The local build script still performs a single-party development setup and is not suitable for production credentials.


## Student onboarding / legacy account limitation

New student registration is restricted to an approved college email domain whose owning issuer is
also approved. Registration does not sign in the user; the user must verify the single-use email link
and then log in manually. Login and protected session requests reject unverified students and students
without an issuer association. Migration `0007` safely backfills only exact domain matches that are
already approved on both sides. Existing student accounts that cannot be linked unambiguously are
not deleted and remain unable to sign in until an administrator links them. The admin user
management screen now supports a one-time association, but the backend permits it only when the
student's exact email domain is approved for the selected already-approved college. Accounts whose
domain remains unapproved still require the domain review first; already-linked accounts cannot be
reassigned through this action.

The new onboarding flow has static source checks and test cases, but its PostgreSQL integration tests
were not run in the current environment because no PostgreSQL service / test database was available.
