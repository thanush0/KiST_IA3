# ProofPass v1.0.0 – Security Overview

This document summarizes the core security controls, threat mitigations, and cryptographic guarantees implemented in ProofPass.

---

## 1. Authentication & Session Security
- **Password Hashing:** Passwords are securely hashed using bcrypt with adaptive cost factors.
- **Session Management:** Sessions are established via cryptographically random tokens stored in HttpOnly, Secure, SameSite=Lax cookies with a 7-day TTL.
- **CSRF Protection:** All state-changing requests (`POST`, `PUT`, `PATCH`, `DELETE`) require a matching `X-CSRF-Token` header validated against the active session record.
- **Account Suspension:** Administrators can immediately suspend any user account (`users.suspended_at`), which invalidates all active authentication sessions.

---

## 2. Zero-Knowledge Cryptographic Guarantees
- **Unforgeability:** EdDSA signatures verified inside the Circom circuit ensure that credentials cannot be forged or tampered with.
- **Revocation Integrity:** Merkle tree inclusion proofs anchored against the issuer's current epoch root prevent the use of revoked credentials. Even if a credential was once valid, bumping the issuer's revocation epoch invalidates old Merkle proofs.
- **Replay Prevention:** Server-generated 254-bit BN254 field element nonces ensure that a proof captured in transit cannot be replayed or reused at another merchant.
- **Double-Spend Protection:** Single-use rules track presented nullifiers (`Poseidon(holderSecret, salt, scope)`), rejecting duplicate presentations of the same credential to the same merchant rule.

---

## 3. Privacy & Data Minimization
- **Zero Attribute Leakage:** Merchants receive *only* `ELIGIBLE` or `NOT_ELIGIBLE` with generic failure codes. No student names, register numbers, dates of birth, or private attributes are ever exposed or stored in verification check records.
- **Data Isolation:** Strict database query scoping (`issuer_id` and `merchant_id`) prevents cross-tenant data access. Student verification history is strictly private to the student account.
- **Encrypted Local Wallet:** Holder secrets and cryptographic credentials remain encrypted in the student's browser vault and are never transmitted to servers in plaintext.
