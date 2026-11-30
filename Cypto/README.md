# ProofPass


> **Release status (2026-11-24):** ProofPass remains a prototype, not a production-ready credential system. The circuit source binds the verifier nonce through a domain-separated Poseidon public output (17 public signals). This archive includes generated ZK artifacts in `build/` and `frontend/public/zk/`; the verification-key metadata reports 17 public signals and the browser/backend artifact copies have matching SHA-256 hashes. Those static checks do not replace a circuit build, proof-generation test, or independent cryptographic review. The local setup script uses a single-party development ceremony and must not be used for real credentials.

Zero-knowledge credentials. A **college** signs a credential for a student, the **student** keeps it
in a wallet and proves claims about it in the browser (for example "I am over 18", without revealing
a date of birth), and a **merchant** verifies the proof.

> **This is a prototype.** The colleges and merchants are simulated environments: there is no real
> college registry, no integration with a real identity provider and no payment system. The
> trusted setup for the circuit is a single-party development ceremony (see
> [Limitations](#limitations)). Do not use it to protect real credentials.

- **Circuit:** circom 2.1.6, Groth16 on BN254, Poseidon, Baby Jubjub EdDSA, a depth-16 Merkle tree and
  4 attribute slots.
- **Backend:** FastAPI, SQLAlchemy 2, PostgreSQL 17, Alembic.
- **Frontend:** React 19, Vite, Tailwind 4, TypeScript. Proofs are generated in the browser.

## Roles

| Role | How it is created | What it can do |
| --- | --- | --- |
| Platform administrator | Server-side CLI only (`python -m app.cli create-admin`) | Review colleges and merchants, manage user suspensions, inspect platform statistics and audit events |
| College (issuer) | `/api/colleges/register`, then approved by an administrator | Define credential types, invite students, bulk issue, revoke |
| Student | Self-registration from an approved college email domain; email verification and manual sign-in required | Hold a wallet, claim credentials, create proofs |
| Merchant | `/api/merchants/register`, then approved by an administrator | Define eligibility rules, create expiring checks, read Eligible / Not eligible |

Student registration is accepted only when both the normalized email domain and its associated college issuer are `APPROVED`. Registration does not create a session. The student must open the one-time email verification link and then sign in manually. A college can issue only while its status is `APPROVED`. A suspended college can still *cancel*
invitations, because that only reduces risk. Platform administrators can also suspend non-admin
accounts. Suspension revokes all active sessions and is enforced both at login and on every
request using an existing session; reactivation permits a fresh login. Administrator accounts are
provisioned only through the server CLI and cannot be suspended through the user-management API.

---

## Phase 2: secure claim invitations and bulk issuance

Before Phase 2, an issuer got a long-lived plaintext "claim code" that anyone who held it could
redeem. Phase 2 replaces it with **per-student, single-use, expiring invitations** that are tied to
a verified email address.

### What changed in the architecture

```
College                     Backend                          Student
  | issue (email + attrs)      |                                |
  |--------------------------->| validate against schema        |
  |                            | create credential (offered)    |
  |                            | create invitation:             |
  |                            |   token = 256 random bits      |
  |                            |   store SHA-256(token) only    |
  |                            | commit, THEN email the link -->| /claim#t=<token>
  |                            |                                | register with approved domain
  |                            |                                | verify email (no session)
  |                            |                                | manually log in
  |                            |<-- claim {token} (session) ----|
  |                            | lock invitation + credential   |
  |                            | check identity, state, expiry  |
  |                            | sign credential (unchanged)    |
  |                            | mark used, log event, commit   |
```

Design decisions worth knowing:

- **The plaintext token exists in exactly two places:** the email, and the student's browser while
  they claim. It is never stored, never returned by an API to the issuer, and never logged.
- **The token is in the URL fragment** (`/claim#t=...`). Browsers never send a fragment to a server,
  so it stays out of access logs and `Referer` headers. The claim page moves it into
  `sessionStorage` (so it survives login or registration) and removes it from the address bar. Every
  API call that carries a token uses a POST body.
- **The claim workflow does not change the credential signature.** The issuer's signature is still
  produced at claim time by the existing Poseidon hash and EdDSA signing step. Separately, the
  presentation circuit source binds the verifier challenge through a domain-separated Poseidon
  public output; see the circuit and artifact limitations above.
- **What the zero-knowledge proof does and does not show.** A verifier learns that the holder owns a
  credential in an issuer's registry and that the requested conditions hold. Binding a credential
  to a *person* happens at claim time through the invited, verified email address; the circuit does
  not prove who that person is, and the proof does not by itself prove the college is a real
  institution (that is the administrator's approval decision).

### Database changes (migration `0003_secure_claim_invitations`)

| Table / column | Purpose |
| --- | --- |
| `users.email_verified_at` | Set when the student opens their verification link |
| `email_verifications` | `user_id`, `token_hash` (SHA-256, unique), `expires_at`, `used_at`, `created_at`: hashed, single-use, expiring verification tokens |
| `credential_claim_invitations` | `id`, `credential_id`, `issuer_id`, `token_hash` (SHA-256, unique), `invited_email`, `expires_at`, `created_at`, `used_at`, `cancelled_at`, `claimed_by`, `delivery_status` |
| `claim_events` | Audit log: `invitation_created`, `claim_succeeded`, `claim_rejected`, `invitation_expired`, `invitation_cancelled`, `reuse_attempt`, `wrong_student_attempt`. Holds ids and a small `detail` object with a reason code - never credential attributes or tokens |
| `credentials.claim_code` | **Dropped.** Old plaintext codes are first set to `NULL`, then the column is removed |

Constraints and indexes include: a unique `token_hash` with a 64-character length check; check
constraints on `delivery_status` (`pending`/`sent`/`failed`) and on `used_at` and `cancelled_at`
never both being set; **a partial unique index allowing at most one open (unused, uncancelled)
invitation per credential**, and another allowing at most one used invitation per credential; and
indexes on `invited_email`, `credential_id` and `(issuer_id, created_at)`. Expiry is evaluated
against `expires_at` at claim time, so it needs no index or background job.

What the migration does to existing data:

- Credentials that were already **claimed are untouched**.
- Credentials that were **offered but unclaimed lose their claim code** (it is never copied into
  the hash column). They stay `offered`; the issuer re-sends an invitation from the dashboard
  ("Send new invitation") with the student's email.
- Existing students have no `email_verified_at`, so they must verify their email once before they can
  claim a new credential. Credentials they already hold are unaffected.
- No rows are deleted. The downgrade restores an empty `claim_code` column and drops the new tables.

### Invitation lifecycle

```
            issue / re-invite
                  |
                  v
   +-------- pending ---------+
   |            |             |
 cancel      (time passes)  claim succeeds
   |            |             |
   v            v             v
cancelled    expired       claimed
```

- **Expiry:** 14 days by default (`INVITATION_TTL_DAYS`). It is checked at claim time on the server.
- **Cancelled and expired invitations never revive.** Sending a new invitation creates a *new* token
  and cancels any open one (reason `replaced`); an old link stays dead.
- A student does not need an account when invited. The email is matched when they claim.
- Deleting an unclaimed offer cancels its invitation first.

### Claim workflow and rules

The student opens the link, registers or logs in with **the invited email address**, verifies that
address, unlocks their wallet and presses *Claim credential*. The server accepts the claim only if
all of these hold:

1. The token matches an invitation (compared by SHA-256 hash).
2. The signed-in student's **normalised** email (trimmed, lower-case) equals the invited email. The
   email always comes from the authenticated session, never from the request.
3. The invitation is unused, not cancelled and not expired.
4. The student's email is verified.
5. The credential is still `offered` and has not itself expired.
6. The issuing college is still `APPROVED`.

Rejections return distinct status codes (409 used, 410 cancelled/expired, 403 unverified) **only
after** the identity check. A different account always receives the same generic `403` and sees no
state and no attributes. Rejected claims are written to `claim_events`.

Claim processing is **one transaction**: it locks the invitation row, then the credential row, then
the issuer row (always in that order), validates, signs, marks the invitation used, records the
event and commits. Two simultaneous requests for one token result in exactly one success (`201`)
and one `409`; a test exercises this and fails if the row lock is removed.

### Manual issuance

Issuer dashboard, *Issue credential*: choose a credential type, enter the **student's email** and the
attribute values, optionally an expiry date. The backend validates the attributes against the
schema, creates the credential and invitation, commits, **then** sends the email. If delivery
fails the credential and invitation still exist, the dashboard shows "Email not delivered", and the
issuer can press *Send new invitation*.

The dashboard shows each invitation's status (pending, claimed, cancelled, expired), the invited
email, the expiry and a cancel action. It never shows the token or its hash, and cannot show the
link again after it was sent.

### Bulk issuance (CSV)

`POST /api/issuer/credentials/bulk` (multipart: `schema_id`, optional `expires_on`, `file`). The
college must be `APPROVED`.

**Format:** UTF-8 text (a BOM and CRLF line endings are fine). The header row must contain `email`,
may contain `name`, and must contain **one column for every field of the chosen credential type**.
Unknown, missing and duplicate columns reject the whole file.

```csv
email,name,date_of_birth,country,tier,verified
asha@student.example.edu,Asha Rao,2004-03-09,IN,3,true
ben@student.example.edu,Ben Ito,2003-11-21,JP,2,false
```

Cell types follow the credential type: `date` is `YYYY-MM-DD`, `number` is a whole number,
`boolean` is `true`/`false` (also `yes`/`no`/`1`/`0`) and `string` is text.

Limits: 256 KB and 200 rows by default (`BULK_MAX_BYTES`, `BULK_MAX_ROWS`). A request that
*declares* more than 512 KB is rejected before its body is read, and the file itself is capped at
`BULK_MAX_BYTES` while being read (`413`).

**File-level problems** (not UTF-8, binary content, bad header, empty, too many rows, malformed
quoting) return `422` and nothing is issued. **Row-level problems** are reported per row and valid
rows still go through, each in its own savepoint:

| Status | Meaning |
| --- | --- |
| `issued` | Credential and invitation created; `delivery` says whether the email was sent |
| `invalid` | Bad email, wrong column count, or an attribute failing schema validation |
| `duplicate` | Same email twice in the file, or a live credential of this type already exists for it |
| `failed` | Unexpected error for that row; the others are unaffected |

The response contains only **masked** email addresses (`a***@student.example.edu`). The dashboard
can download the report as CSV; every cell passes through a **formula-injection guard** (a cell
starting with `=`, `+`, `-`, `@`, tab or CR gets a leading `'`), because spreadsheet programs run such
cells as formulas. A template matching the chosen credential type can be downloaded from the dialog.

### API endpoints

New:

| Method and path | Who | Purpose |
| --- | --- | --- |
| `POST /api/invitations/lookup` | public | State of a token: `invalid`, `claimed`, `cancelled`, `expired`, or `pending` with the college name, a masked email and the expiry. Never attributes |
| `POST /api/issuer/credentials/{id}/invitations` | approved college | Send a new invitation (replaces any open one) |
| `GET /api/issuer/invitations/{id}` | owning college | Status and event history (no token) |
| `POST /api/issuer/invitations/{id}/cancel` | owning college | Cancel a pending invitation |
| `POST /api/issuer/credentials/bulk` | approved college | CSV issuance with per-row report |
| `POST /api/auth/verify-email` | public (token) | Verify an email address |
| `POST /api/auth/resend-verification` | public (`{"email": "student@college.edu"}`) | Enumeration-resistant resend request (60 s cooldown; IP rate limited) |

Changed:

| Endpoint | Change |
| --- | --- |
| `POST /api/issuer/credentials` | Requires `recipient_email`; `recipient` is now an optional display name; creates and emails an invitation; returns the invitation summary |
| `GET /api/issuer/credentials` | Each credential carries its latest `invitation` object; `claim_code` removed |
| `DELETE /api/issuer/credentials/{id}` | Cancels the open invitation first |
| `POST /api/wallet/offers/preview` and `/claim` | Body is `{"token": ...}` instead of `{"code": ...}`; identity, state and verification checks as above |
| `POST /api/auth/register` | Requires a domain and owning issuer that are both approved; creates an unverified student without a session and returns `registered` plus `verification_sent` |
| `POST /api/auth/verify-email` | Consumes a single-use, expiring token; does not sign in the student |
| `POST /api/auth/resend-verification` | Public, generic response; body contains the email; 60-second per-account cooldown |
| `POST /api/auth/login` | Blocks suspended and unverified student accounts, and students without an issuer association |
| `GET /api/auth/me` and login responses | Student `issuer_id` and safe college `{id, name}` association included |

In-memory rate limits apply per client IP: 20 requests per minute for token lookup and wallet
offers, 10 for email verification/resend, and 10 for bulk upload.

### Email

`backend/app/mailer.py` has two production-relevant backends, chosen by `MAIL_BACKEND`:

**Console (development, the default).** Nothing is sent. The log shows the message with the token
**masked** (only the first 4 characters) and the recipient masked. To make the flow usable in
development, the *complete* message is also written to `.dev-outbox/` (file mode `0600`, git-ignored):

```bash
ls -t .dev-outbox | head -1                      # newest message
cat ".dev-outbox/$(ls -t .dev-outbox | head -1)" # contains the full claim link
```

Delete the folder when you are done; it holds live links. The console backend is rejected when
`ENVIRONMENT=production`.

**SMTP (required in production).** Configure through environment variables only:

```bash
MAIL_BACKEND=smtp
MAIL_FROM="ProofPass <no-reply@example.org>"
SMTP_HOST=smtp.example.org
SMTP_PORT=587
SMTP_USERNAME=your-smtp-username
SMTP_PASSWORD=your-smtp-password
SMTP_STARTTLS=true      # or SMTP_SSL=true with SMTP_PORT=465
```

Put the real values in your private `.env` (never commit it; `.env.example` has placeholders only).
Delivery **fails safely**: a bad configuration or an unreachable server makes the send return
`False`; the app keeps running, only the exception class is logged (never the address, the token
or the password), and the issuer sees "Email not delivered" and can resend. Headers are built with
Python's `EmailMessage`, which rejects CR/LF, so a hostile address or name cannot inject headers.

The email contains the college name, a short explanation, the claim link, the expiry date and the
register/log-in instruction. It contains no credential attributes.

A third backend, `memory`, exists for the test suite and is rejected outside `ENVIRONMENT=test`.

### Frontend

- `/claim` - the student claim page: invalid, expired, cancelled and already-claimed states; sign-in
  and register actions; a "verify your email" step; wallet unlock; a preview of the credential
  (visible only to the invited student); the claim action; a success screen and a redirect to the
  wallet.
- `/verify-email` - opened from the verification email; success directs the student to manual login.
- The public login and registration pages expose the verification / resend journey without requiring an authenticated session.
- Wallet: the "claim" box now accepts the emailed link and hands off to `/claim`.
- Issuer dashboard: invitation status, expiry, delivery failures, cancel, send-new-invitation,
  manual issuance with the student's email, and CSV bulk issuance with a row-level results table
  and a downloadable report. A banner explains pending, rejected and suspended states.

### Migration instructions

Migrations are **not applied automatically**. Review the full migration history, take a verified backup, and check the current revision before upgrading. The current head includes `0007_student_college_association`, which adds a nullable `users.issuer_id` foreign key and backfills only unambiguous matches where both the email domain and issuer are approved. Existing rows are retained; unmatched legacy students remain unassociated and cannot sign in until their college association is remediated. Then:

```bash
cd ~/ProofPass/backend
conda activate ai          # Python 3.11 environment with the backend requirements
python -m alembic -c ../database/alembic.ini current
python -m alembic -c ../database/alembic.ini history
python -m alembic -c ../database/alembic.ini upgrade head
```

Do not downgrade a production database as a routine rollback. For a reviewed, disposable test database, the new association migration can be reversed with `python -m alembic -c ../database/alembic.ini downgrade 0006`; this drops only the association column and its index/foreign key, not users or issuers. To inspect SQL without applying it, use `python -m alembic -c ../database/alembic.ini upgrade head --sql`. The API will not work correctly against a schema that is behind the required migration head. Historical downgrade paths affect earlier invitation migrations and are not a substitute for restoring a tested backup; review every intervening migration before using them.

### Tests

```bash
npm run test:circuit                  # circuit (node:test)
cd backend && python -m pytest        # backend; needs a reachable PostgreSQL (see below)
npm --prefix frontend run test        # frontend unit tests (vitest)
npm --prefix frontend run build       # type-check and production build
npm --prefix frontend run lint        # tsc + eslint
```

The backend tests create a **throwaway database** (`proofpass_test_<random>`) on the server in
`DATABASE_URL`/`TEST_DATABASE_URL`, run the real migrations through the latest revision, use the real ZK worker
and real Groth16 proofs, and drop the database afterwards. Only point these variables at a dedicated test database administrator connection; the fixture creates and drops its own randomly named database. They never touch your development data.
Phase 2 tests are in `backend/tests/test_invitations.py` (storage, claim rules, concurrency,
cancellation, wrong student, verification, bulk CSV, mailer, and end-to-end
register -> claim -> prove -> verify).

---

## Phase 3: merchant integration and eligibility verification

A merchant is now a reviewed business, not just an account, and a verification is an expiring,
server-issued **check** bound to that merchant. The circuit, the Groth16 verifier and the wallet
prover are unchanged.

> **The demo shop is a demonstration.** `/shop/<merchant id>` is a simulated storefront with
> sample products and no checkout. It does **not** mean any real website supports ProofPass. A
> real merchant integrates by calling the verifier API (below) from its own server.

### Merchant registration and approval

1. `/register/merchant` (API: `POST /api/merchants/register`) creates the owner account and a
   `MerchantProfile` with status `PENDING_VERIFICATION`. Registration does not make the merchant
   trusted. `POST /api/auth/register` no longer accepts `role=merchant`.
2. An administrator reviews it (`/app/admin`, or `POST /api/admin/merchants/{id}/approve|reject|
   suspend|reactivate`; reject and suspend need a reason). Every action is written to the admin
   audit log. Administrators see counts only, never which students were checked.
3. Only an `APPROVED` merchant can create rules (`/api/verifier/requests`) or checks. A merchant that
   is later suspended can no longer receive proofs: its open checks stop yielding a challenge and
   proofs are refused (HTTP 409). It can still cancel checks.
4. The business name and sign-in email are fixed after review. A merchant may edit its description,
   website, category, student-discount percentage and the rule used by the demo shop.

### Merchant dashboard

- `/app/merchant`: profile, approval status and reason, demo-shop settings.
- `/app/verifier`: eligibility **rules** (what to prove). Disabled until approved.
- `/app/checks`: create a check (rule, optional reference, validity window), copy the link or show
  the QR code, watch status, cancel pending checks, filter history and page through it.

Everything is scoped to the signed-in merchant; another merchant's check or rule answers 404.

### Verification lifecycle

```
merchant (server)             ProofPass backend                        student wallet
POST /api/verifier/checks --> picks nonce, time, bounds, expiry
        <-- check id, verify_url
share /check/<id> ------------------------------------------------>  GET /api/checks/<id>
                                                                      shows merchant + conditions,
                                                                      student approves, proof is
                                                                      built in the browser
                              <-- POST /api/checks/<id>/proofs
                              verifies, settles ELIGIBLE / NOT_ELIGIBLE
GET /api/verifier/checks/<id> --> outcome only
```

States: `PENDING`, `ELIGIBLE`, `NOT_ELIGIBLE`, `CANCELLED`, `EXPIRED` (derived from the clock).
Merchants treat anything other than `ELIGIBLE` as a no.

- The **nonce** is a random BN254 field element from `secrets`, unique per check, and never returned
  to the merchant. The verification time and the condition bounds are fixed by the server when the
  check is created.
- Default validity is `CHECK_TTL_SECONDS` (600); a merchant may ask for 60 s to 24 h but the
  server caps it at `CHECK_MAX_TTL_SECONDS` (3600). Open checks per merchant are capped at
  `MAX_OPEN_CHECKS_PER_MERCHANT` (200).
- A check settles once. After that every answer, including a replay of the same proof, gets one
  generic "no longer open" 409. A proof built for one check fails on any other (`mismatch`).
- A failed proof is a normal outcome: the check becomes `NOT_ELIGIBLE` with a generic reason and the
  failure is committed. Only `outdated_registry` (the issuer's registry changed mid-proof) may be
  retried, at most 3 attempts.
- The wallet may report that it cannot prove (`no_matching_credential`, `credential_expired`,
  `credential_revoked`, `conditions_not_met`, `declined`). That can only deny, never grant.

### Student presentation

`/check/<id>` shows who is asking, the credential type and issuer, the exact conditions, that the
merchant learns only Eligible / Not eligible, and a countdown. Nothing is proven until the student
clicks **Approve and prove**. Sign-in, wallet unlock, credential choice and the result screen are
handled on the same page.

### What the server checks

The proof is verified with the same circuit verification key as before. Beyond that, for a check:
the proof is valid; the 17 public signals match what the server issued (including the constrained challenge commitment) (issuer key, schema hash,
registry root, time, bounds, per-rule scope and the nonce); the issuer is `APPROVED` and the root is
from its current revocation epoch (so a revoked credential cannot be used with a fresh registry);
the credential has not expired at the check's time (enforced inside the circuit); the check is
unexpired, not cancelled and belongs to the merchant whose rule it is; the merchant is `APPROVED`;
and single-use rules reject a nullifier already seen. No client-supplied "eligible" value is read
anywhere: `/api/checks/<id>/decline` can only move a pending check to `NOT_ELIGIBLE`.

### What a merchant can see

`id`, rule name, your own reference, status, `ELIGIBLE` / `NOT_ELIGIBLE`, a generic reason,
attempt count and timestamps. Never a name, email, date of birth, register number, attribute,
proof, nullifier or account id. `verification_checks` has no column that could hold them.

### Demo shop workflow

1. The merchant picks a rule and a discount in `/app/merchant`.
2. A student opens `/shop/<merchant id>` (public; 404 unless the merchant is approved and
   `DEMO_SHOP_ENABLED` is on, which is off by default in production), adds sample products and
   presses **Verify student discount**.
3. The browser calls `POST /api/shops/<id>/checks`, naming only the shop. The server picks the rule,
   nonce, expiry and bounds. This endpoint stands in for the shop's own server.
4. The student answers on the same page. The page then re-reads `GET /api/checks/<id>` and applies
   the discount only if the server says `ELIGIBLE`. Prices are sample data computed in the browser;
   "Place demo order" charges and ships nothing.

### Database changes (migration `0004_merchant_profiles_checks`)

- `merchant_profiles`: owner (unique), business name, description, email, website, category,
  status (`PENDING_VERIFICATION|APPROVED|REJECTED|SUSPENDED`), status reason, reviewer, timestamps,
  `shop_rule_id`, `student_discount_percent` (1-90). Check constraints on status and percent.
- `verification_checks`: merchant, rule (nullable, `SET NULL`), rule-name snapshot, reference,
  unique `nonce`, `issued_time`, bounds, status, reason, attempts, `expires_at` (indexed),
  timestamps; index `(merchant_id, created_at)`.
- Backfill: every existing merchant user gets a `PENDING_VERIFICATION` profile (business name = the
  user's name). **Existing merchants must be approved before they can work again.**
- Downgrade drops both tables and leaves accounts untouched.

### API endpoints

| Method and path | Who | Purpose |
| --- | --- | --- |
| `GET /api/merchants/categories` | public | Category list |
| `POST /api/merchants/register` | public | Register a business (pending) |
| `GET`, `PATCH /api/merchants/me` | merchant | View / update permitted profile fields |
| `POST /api/verifier/requests` (existing) | approved merchant | Create a rule |
| `POST /api/verifier/checks` | approved merchant | Create a check; returns `verify_url` |
| `GET /api/verifier/checks` | merchant | History (`status`, `limit`, `offset`) |
| `GET /api/verifier/checks/{id}` | owner | Authoritative result |
| `POST /api/verifier/checks/{id}/cancel` | owner | Cancel a pending check |
| `GET /api/checks/{id}` | holder of the link | What is asked, plus the challenge while open |
| `POST /api/checks/{id}/proofs` | holder of the link | Submit the proof; returns the verdict |
| `POST /api/checks/{id}/decline` | holder of the link | Report that no proof will be made |
| `GET /api/shops/{merchant_id}` | public | Demo shop details |
| `POST /api/shops/{merchant_id}/checks` | student | Start a demo-shop check |
| `GET /api/admin/merchants`, `POST /api/admin/merchants/{id}/{action}` | admin | Review |

Mutating calls require the session cookie and `X-CSRF-Token`, like the rest of the API. Rate limits
(per IP, per minute): merchant registration 10, check creation (including shops) 60, proof
submission 40.

### Integrating a real store

The store's **server** signs in as its merchant account, calls `POST /api/verifier/checks`, sends the
customer to `verify_url`, and later reads `GET /api/verifier/checks/{id}`, granting the discount only
on `eligibility == "ELIGIBLE"`. The browser must never be trusted to report the result. There is no
published SDK or API-key authentication yet: the API uses cookie sessions.

### Migration instructions

Not applied automatically. If your database is at `0002`, `upgrade head` applies **both** `0003` and
`0004`:

```bash
cd ~/ProofPass/backend
conda activate ai
python -m alembic -c ../database/alembic.ini current
python -m alembic -c ../database/alembic.ini upgrade 0003:0004 --sql   # preview (0002:0003 for the first)
python -m alembic -c ../database/alembic.ini upgrade head
```

Undo only Phase 3 with `downgrade 0003`.

### Phase 3 tests

```bash
npm run test:circuit
cd backend && python -m pytest                 # includes tests/test_merchants.py
npm --prefix frontend run test && npm --prefix frontend run build
```

`backend/tests/test_merchants.py` covers registration and approval, suspension, profile limits,
cross-merchant isolation, nonce uniqueness and server-controlled expiry, valid / corrupted /
tampered / cross-check / cross-merchant proofs with real Groth16 proofs, replay, single-use,
expiry, cancellation, credential expiry, revocation, decline, history, privacy of every response,
the demo shop, rate-limit rules and the migration (upgrade with backfill, downgrade).

### Phase 3 limitations

- **The circuit has no merchant (audience) input.** Binding a proof to a merchant rests on the
  server-issued per-rule `scope`, the per-check nonce and expiry, and the wallet showing the
  requester's name. A proof is useless at another check, but this is not enforced by the circuit.
- **Credential expiry is judged at check creation time** (the proof's `currentTime`), not at
  submission, so a credential can be accepted up to the check's validity window after it expires.
- **Nullifiers are stable per rule**, so a merchant can tell that two checks on the same rule came
  from the same credential.
- **Credentials can be shared** by whoever holds the wallet secret and credential; person-binding is
  the claim-time email check only.
- **Merchant business emails are not verified**, and names are only reviewed by an administrator;
  there is no impersonation or duplicate-name detection.
- **Merchants authenticate with cookie sessions**, not API keys; there is no SDK or webhook.
- **The demo shop endpoint stands in for a shop's server** and is off by default in production.
- **The rate limiter is in memory** and per process.
- **Administration UI:** college applications, merchants, users, email-domain review and audit history have dashboard views. Issuer approval and email-domain approval remain separate administrative decisions; the current UI is not a complete system-health/configuration console.
- **Existing merchants are `PENDING_VERIFICATION` after the migration** and their rules do not work
  until approved.

---

## Running locally

```bash
bash scripts/setup-env.sh                  # writes .env with generated secrets (never overwrites)
python -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
npm ci                                     # root ZK worker dependencies
npm --prefix frontend ci                  # React/Vite dependencies
docker compose up -d db                    # PostgreSQL on 127.0.0.1:${POSTGRES_PORT:-5433}
(cd backend && python -m alembic -c ../database/alembic.ini upgrade head)
(cd backend && python -m app.cli create-admin --email admin@proofpass.local --name "Platform Admin")  # hidden password prompt
# non-interactive provisioning reads the password from stdin; never pass it as an argument
# printf '%s\n' "$ADMIN_PASSWORD" | (cd backend && python -m app.cli create-admin --email ... --name ... --password-stdin)
npm run dev:backend                        # run from repository root; http://localhost:8000
npm run dev:frontend                       # run from repository root; http://localhost:5173
```

The archive currently contains artifacts in `build/` and matching browser copies in `frontend/public/zk/`. Their presence and static metadata are not proof that a trusted setup is production-safe or that end-to-end proof generation has passed. `npm run build:circuit` rebuilds the artifacts using the development setup script.

## Docker deployment

The full-stack image builds the React application, runs the FastAPI service, serves the browser
assets, and starts PostgreSQL through Compose. The supplied archive includes generated ZK artifacts
under `build/` and `frontend/public/zk/`. Install Node.js 22.12+, the project npm dependencies, and
Circom 2.1.6 only when rebuilding circuit artifacts. The archive already includes generated artifacts;
rebuilding them uses the development-only trusted-setup script, not a production multi-party ceremony:

```bash
npm ci
npm --prefix frontend ci
cp .env.example .env
# Set POSTGRES_PASSWORD, SECRET_KEY (at least 32 random characters), PUBLIC_ORIGIN,
# and SMTP settings in .env before production use.
docker compose --profile app up --build -d
```

The Docker build intentionally fails if `build/verification_key.json` or the browser `.wasm` /
`.zkey` files are missing, rather than starting an application whose proof verification is broken.
For a public deployment, replace the development trusted setup with a reviewed multi-party
ceremony and configure HTTPS, secure cookies, SMTP, backups, and operational monitoring.

## Limitations

- **Prototype with simulated colleges and merchants.** Approval is a manual administrator decision
  over uploaded documents; nothing is checked against a real registry.
- **Development trusted setup.** The Groth16 proving key comes from a single-party powers-of-tau
  ceremony. A production deployment needs a real multi-party ceremony.
- **The proof shows registry membership and satisfied conditions, not the identity of the holder.**
  Person-binding is the claim-time email check; anyone who controls the invited mailbox can claim.
- **Email is a single point of trust.** If the invited mailbox is compromised, so is the invitation.
  Invitations are single-use, expire and can be cancelled to limit the window.
- **SMTP sends are synchronous**, after the database commit, so a large bulk upload sends emails
  inside the request. There is no retry queue; failed deliveries are marked and resent manually.
- **The rate limiter is in memory** and per process; use a shared limiter behind multiple workers.
- **Legacy student association:** migration `0007` links only students whose email domain maps to one approved domain and one approved issuer. Other existing students are preserved but remain unassociated and are blocked from login. An administrator can perform a one-time association in user management only after the exact domain and owning college are approved; an already-linked student cannot be reassigned through that action.
- **Student email onboarding:** approved-domain registration, single-use email verification, public cooldown-limited resend, no auto-login, and verified-login enforcement are implemented in the current source. The PostgreSQL integration suite was not executable in the audit environment, so these paths still require database-backed execution before release.
- **Uploads are spooled to disk by the multipart parser before the 256 KB check** runs; the
  declared request size is rejected earlier, but a client that lies about it can still make the
  server buffer a larger body. Put a body-size limit on your reverse proxy.
- Browser end-to-end coverage and a complete production deployment run remain release blockers until they are executed in a provisioned environment.
