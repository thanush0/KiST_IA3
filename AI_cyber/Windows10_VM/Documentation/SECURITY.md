# Security Notes

## Implemented controls (as supplied)
- Agent bearer tokens are hashed at rest on the Central Server.
- Agent enrollment can require `AGENT_ENROLLMENT_SECRET`.
- Admin password hashes and signed bearer tokens are used by the Central Server.
- Request validation, per-process rate limiting, event ownership checks, audit records, and safe CSV export handling are present.
- Agent offline queue and credential files apply restrictive permissions where supported.

## Required before production
- Enforce HTTPS at a trusted reverse proxy; configure certificates and HSTS there.
- Implement server-side role/permission authorization beyond the single ADMIN role.
- Implement administrator-token revocation and robust session invalidation.
- Add distributed rate limiting and account lockout policy.
- Pin and continuously audit dependencies for every supported platform.
- Use PostgreSQL or another supported production database with tested backup/restore.
- Perform threat modelling, penetration testing, load testing, and OS-level installer testing.
- Define retention, access, incident response, and privacy review policies with the lab owner.

## Data minimization
The agent must not collect keystrokes, screenshots, clipboard contents, credentials, browser contents, document contents, or packet payloads. Optional file monitoring is disabled by default, must be explicitly allowlisted, and reports counts only.

## Development warning
The example configuration uses localhost HTTP to make local development possible. Never expose this configuration to an untrusted network. Set `TLS_VERIFY=true` and use an HTTPS server URL for deployment.
