# Architecture, Security, Data and Operations Notes

## Data flow
Lab agent -> bearer-token authentication -> Pydantic event validation -> duplicate check -> SQLAlchemy persistence -> transparent rule assessment / optional configured pipeline -> prediction record -> investigation alert -> authenticated dashboard API.

## Event contract
Accepted event types include the current agent collector names: LOGIN_ACTIVITY, FILE_ACTIVITY, USB_ACTIVITY, NETWORK_ACTIVITY, SYSTEM_HEALTH and SYSTEM_ACTIVITY, plus granular LOGIN_SUCCESS, LOGIN_FAILURE, FILE_ACCESS, SENSITIVE_RESOURCE_ACCESS, USB_CONNECTED, USB_TRANSFER, DATA_TRANSFER, AFTER_HOURS_ACTIVITY and EXTERNAL_CONNECTION. Events require timezone-aware timestamps, event_id, authenticated agent_id, computer_id and metadata object. Batch size defaults to 100.

## Risk policy (baseline)
The built-in baseline assigns documented additive points for repeated login failures, sensitive resource counts, data transfer volumes, USB connection, external connection and after-hours activity. 40+ is MEDIUM and creates an alert; 70+ is HIGH. These are configurable-by-code starter heuristics, not calibrated probabilities and not validated organizational policy. Review before production.

## ML contract
A trusted Joblib object must implement `predict` and preferably be a sklearn Pipeline containing the fitted preprocessing steps. A companion JSON must provide `feature_names` exactly in training order. The present agent metadata fields are not sufficient to infer every feature in the requested feature list; the server deliberately does not fabricate missing behavioural history. The baseline currently uses interval login failures, configured file-change counts, removable-volume connects and host-wide transfer volume. Extend the feature extractor using approved telemetry and historical windows before connecting a production model.

## Security notes
Agent secrets are stored as SHA-256 digests; plaintext token is returned only at registration. Administrator passwords use PBKDF2-HMAC-SHA256 with per-password random salts. Admin API tokens are HMAC-signed and expire after 8 hours. Use a high-entropy secret key. HTTPS must be provided by a private reverse proxy or equivalent. Registration can be protected by `AGENT_ENROLLMENT_SECRET` and the `X-Enrollment-Code` header. The existing agent client must be updated to send that header before enabling the setting. Agent token rotation is available to admins. A process-local rate limiter is only a development guardrail; use a reverse proxy limit for production. No event metadata is copied to application logs.

## Database
SQLite is suitable for single-server development. Set DATABASE_URL to a PostgreSQL SQLAlchemy URL for multi-computer production. Initial tables are created at startup; Alembic migrations are not included in this first deliverable. Configure backups, access control, retention and restore tests before deployment.

## Limitations
No trained ML model or training data was included. No dashboard frontend was included. Notification delivery, WebSocket/SSE, distributed rate limiting, model metrics evaluation, role/permission matrix beyond admin, PostgreSQL integration test, migrations and production installer are not included in this initial server build. Alerts support analyst assignment, status and notes; punitive response actions are intentionally absent.
