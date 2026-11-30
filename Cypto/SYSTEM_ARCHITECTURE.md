# ProofPass v1.0.0 – System Architecture

This document describes the system architecture of **ProofPass**, detailing its security boundaries, data models, cryptographic components, and role segregation.

---

## 1. High-Level Architecture

ProofPass is structured as a decoupled web application:
- **Backend:** Python FastAPI service providing RESTful endpoints, cryptographic verification workers, database management via SQLAlchemy, and Alembic migrations.
- **Frontend:** React 19 single-page application built with Vite, Tailwind CSS v4, and TypeScript, communicating securely with the backend via HttpOnly cookies and CSRF headers.
- **Database:** PostgreSQL (with JSONB support for attribute storage and vault encryption).
- **ZKP Layer:** Circom 2 circuits compiled to WebAssembly (WASM) and Groth16 proving/verification keys (`.zkey`), executed client-side via snarkjs.

---

## 2. Core Entities & Database Models

- **`users`**: Accounts supporting roles (`student`, `college`, `merchant`, `admin`), password hashing, email verification status, account suspension timestamps (`suspended_at`), and nullable `issuer_id` association for students. The association is added by migration `0007`; unmatched legacy students are retained without an inferred college.
- **`issuers`**: College profiles holding EdDSA public/private signing keys, application metadata, approval status (`PENDING_VERIFICATION`, `APPROVED`, `REJECTED`, `SUSPENDED`), and Merkle tree roots. A student can register only against an approved issuer owning the exact approved email domain.
- **`credential_schemas`**: Definitions of credential structures (up to 4 typed fields: number, date, boolean, string) and schema hashes.
- **`credentials`**: Issued credentials containing attribute values, EdDSA signatures, Merkle tree leaf indices, validity expiries, and claim statuses (`offered`, `active`, `revoked`).
- **`credential_claim_invitations`**: Secure claim links sent via email (holding SHA-256 hashes of one-time tokens rather than plaintext tokens).
- **`merchant_profiles`**: Business profiles reviewed by platform administrators, storing category, website, shop rule configuration, and discount percentages.
- **`verification_requests`**: Eligibility rules defined by merchants (predicates such as age $\ge$ 18) mapped to specific credential schemas and scopes.
- **`verification_checks`**: Ephemeral, server-issued verification sessions containing cryptographic nonces, validity windows, and authoritative outcomes (`PENDING`, `ELIGIBLE`, `NOT_ELIGIBLE`, `CANCELLED`).
- **`admin_action_logs`**: Immutable audit trails recording administrative reviews, approvals, rejections, and suspensions.

---

## 3. Student onboarding and session boundary

Student registration normalizes the email domain, requires an `APPROVED` domain record and an
`APPROVED` owning issuer, and stores the issuer association on the student account. Registration
creates no session. The verification token is generated randomly and only its SHA-256 hash is
stored; token verification is single-use and expiry-limited. A successful verification does not
log in the user. Login independently enforces email verification, issuer association and account
suspension checks. The public resend endpoint has a generic response, account cooldown and IP rate
limit to reduce account enumeration and email abuse.

## 4. Cryptographic Pipeline

1. **Key Generation:** Colleges generate an EdDSA keypair over the BN254 curve during registration.
2. **Credential Issuance:** The college encodes attribute values into field elements, computes a Poseidon commitment (`cred_hash`), inserts the leaf into a Sparse Merkle Tree, and signs the root and hash with its private key.
3. **Wallet Storage:** The student claims the credential via a secure email invitation token and stores the signed credential and cryptographic salt encrypted in the browser's local vault.
4. **Proof Generation:** When presented with a merchant check, the browser loads `proofpass.wasm` and `proofpass.zkey`, executing snarkjs locally to produce a Groth16 proof demonstrating:
   - Valid EdDSA signature from an approved college.
   - Merkle inclusion in the college's current epoch root.
   - Satisfied attribute predicates (e.g., age $\ge$ 18).
   - Valid temporal constraints (`currentTime < expiry`).
   - Correct nullifier derivation (`Poseidon(holderSecret, salt, scope)`).
5. **Backend Verification:** The FastAPI backend uses the compiled verification key to cryptographically verify the Groth16 proof and public signals before settling the check.
