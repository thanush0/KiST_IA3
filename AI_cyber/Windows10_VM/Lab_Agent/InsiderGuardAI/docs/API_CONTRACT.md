# Central Server API contract (verified against insiderguard_central_server)

- Register: `POST /api/v1/agents/register`, JSON `{hostname, operating_system, agent_version}`, optional header `X-Enrollment-Code` (from `ENROLLMENT_CODE`; required when the server sets `AGENT_ENROLLMENT_SECRET`). Response `{agent_id, token}`.
- Heartbeat: `POST /api/v1/agents/heartbeat`, `Authorization: Bearer <token>`.
- Batch: `POST /api/v1/activity/batch`, Bearer token, `{events:[...]}` (max 100). Response `{accepted_event_ids, duplicate_event_ids, acknowledged_event_ids, duplicate_count}`. The agent acknowledges `acknowledged_event_ids`; for older servers it falls back to `accepted_event_ids + duplicate_event_ids`, then to a bare `accepted:true`. It never acknowledges an id it did not send.
- Event: `{event_id, agent_id, computer_id (=hostname, must equal the registered name), user_id|null, timestamp (ISO-8601 UTC), event_type, metadata, agent_version}`.
- Errors: 401 (revoked/expired/rotated token - events stay queued; credentials file is re-read), 403/413/422 (permanent: the batch is re-sent event by event and refused events are quarantined with status `rejected`), 429/5xx/network (retry).
- Use HTTPS. Plain HTTP works but logs a warning.
