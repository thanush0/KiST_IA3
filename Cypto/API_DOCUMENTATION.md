# ProofPass v1.0.0 – API Documentation

ProofPass provides a RESTful JSON API secured via HttpOnly session cookies and CSRF validation headers (`X-CSRF-Token`).

---

## Endpoint Summary

### Authentication (`/api/auth`)
- `POST /api/auth/register` — Create an unverified student only when the normalized email domain and its issuer are approved; returns `{registered, verification_sent}` and does not create a session.
- `POST /api/auth/verify-email` — Public single-use token verification; does not create a session.
- `POST /api/auth/resend-verification` — Public resend request with JSON body `{email}`; uses a generic response and 60-second per-account cooldown.
- `POST /api/auth/login` — Sign in; suspended or unverified students and students without an issuer association are rejected.
- `POST /api/auth/logout` — Terminate session.
- `GET /api/auth/me` — Return current user profile and CSRF token.
- `PATCH /api/auth/profile` — Update user name.
- `POST /api/auth/change-password` — Change password and re-encrypt vault.

### Colleges (`/api/colleges`)
- `GET /api/colleges/types` — List college types.
- `POST /api/colleges/register` — Register college application with supporting documents.

### Issuer / College Dashboard (`/api/issuer`)
- `GET /api/issuer` — Get issuer profile, stats, and submitted email domains with their review status.
- `PATCH /api/issuer` — Update description and website.
- `GET /api/issuer/schemas` — List credential schemas.
- `POST /api/issuer/schemas` — Create credential schema.
- `DELETE /api/issuer/schemas/{id}` — Delete unused schema.
- `GET /api/issuer/credentials` — List issued credentials.
- `POST /api/issuer/credentials` — Issue credential and mail secure invitation.
- `POST /api/issuer/credentials/{id}/revoke` — Revoke credential (increments epoch).
- `POST /api/issuer/credentials/bulk` — CSV bulk issuance.

### Student Wallet (`/api/wallet`)
- `GET /api/wallet/identity` — Get holder commitment and vault.
- `PUT /api/wallet/identity` — Set wallet identity commitment.
- `GET /api/wallet/credentials` — List claimed active credentials.
- `POST /api/wallet/offers/preview` — Preview invited credential attributes.
- `POST /api/wallet/offers/claim` — Claim credential into browser wallet.

### Merchants (`/api/merchants`)
- `GET /api/merchants/categories` — List business categories.
- `POST /api/merchants/register` — Register business profile (pending review).
- `GET /api/merchants/me` — Get merchant profile.
- `PATCH /api/merchants/me` — Update merchant profile and shop settings.

### Verifier & Checks (`/api/verifier`, `/api/checks`, `/api/shops`)
- `GET /api/verifier/requests` — List eligibility rules.
- `POST /api/verifier/requests` — Create verification rule.
- `POST /api/verifier/checks` — Create expiring check (server nonce).
- `GET /api/checks/{id}` — Public check view and challenge package.
- `POST /api/checks/{id}/proofs` — Submit ZK proof and settle check (`ELIGIBLE` / `NOT_ELIGIBLE`).
- `POST /api/checks/{id}/decline` — Decline verification request.
- `GET /api/shops/{merchant_id}` — Public demo shop info.
- `POST /api/shops/{merchant_id}/checks` — Start demo shop check.

### Platform Administrator (`/api/admin`)
- `GET /api/admin/stats` — Real system statistics.
- `GET /api/admin/college-domains` — List submitted college email domains for review (`status`, `q`, `limit`, `offset`); returns `domains` and filtered `total`.
- `POST /api/admin/college-domains/{id}/approve|reject` — Approve or reject a college email domain. This review is separate from issuer approval; both must be approved for student registration.
- `GET /api/admin/colleges` — List colleges with status/search filters and bounded pagination (`status`, `q`, `limit`, `offset`); returns `colleges` and `total`.
- `GET /api/admin/colleges/{id}` — College detail and documents.
- `POST /api/admin/colleges/{id}/approve|reject|suspend|reactivate` — College review actions.
- `GET /api/admin/merchants` — List/search merchant profiles (`status`, `q`, `limit`, `offset`); returns `merchants` and filtered `total`.
- `POST /api/admin/merchants/{id}/approve|reject|suspend|reactivate` — Merchant review actions.
- `GET /api/admin/users` — Search/filter user accounts (`q`, `suspended`, `limit`, `offset`); returns `users` and filtered `total`.
- `POST /api/admin/users/{id}/college-association` — One-time association for an unlinked student; backend requires an exact approved email-domain match and an approved college, and records an audit event.
- `POST /api/admin/users/{id}/suspend` — Suspend a non-admin account, revoke all sessions, and record the reason.
- `POST /api/admin/users/{id}/reactivate` — Reactivate a suspended account; the user must sign in again.
- `GET /api/admin/audit-log` — Paginated audit log entries (`limit`, `offset`); returns `entries` and `total`.
- The unsafe `/api/admin/settings` endpoints are intentionally not exposed; privileged account roles are provisioned through the server-side CLI.


## Student registration contract

Registration accepts only a student role. The email address is normalized before lookup. The exact
domain must have an `APPROVED` `college_email_domains` record, and that record's issuer must also
be `APPROVED`. A new student is linked through `users.issuer_id`. A successful response is:

```json
{ "registered": true, "verification_sent": true }
```

`verification_sent` is `false` when the configured mailer does not confirm delivery; the account is
still created and no session is issued. Verification tokens are stored as SHA-256 hashes, expire,
and can be consumed only once. Verification returns `{ "verified": true }` but does not sign the
student in. The student must manually call login after verifying. The public resend endpoint accepts
`{ "email": "student@college.edu" }`, deliberately returns a generic message regardless of whether
an account exists, and enforces a 60-second account cooldown plus the configured IP rate limit.

Login rejects suspended users and rejects student accounts with no issuer association or no verified
email. The `GET /api/auth/me` user representation includes `issuer_id` and a safe `college` object
containing only the college ID and name. Migration `0007_student_college_association` adds this link
without deleting existing users.
