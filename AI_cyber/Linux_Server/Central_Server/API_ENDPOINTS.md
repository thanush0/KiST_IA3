# Implemented API endpoints

## Public / agent
- `GET /health`
- `POST /api/v1/agents/register`
- `POST /api/v1/agents/heartbeat`
- `POST /api/v1/activity`
- `POST /api/v1/activity/batch`

## Administrator bearer token
- `POST /api/v1/auth/login`
- `GET /system/status`
- `GET /api/v1/agents`
- `GET /api/v1/agents/{agent_id}`
- `PATCH /api/v1/agents/{agent_id}/status`
- `POST /api/v1/agents/{agent_id}/rotate-token`
- `GET /api/v1/activity` and `/api/v1/activity/{event_id}`
- `GET /api/v1/predictions` and `/api/v1/predictions/{prediction_id}`
- `GET /api/v1/alerts` and `/api/v1/alerts/{alert_id}`
- `PATCH /api/v1/alerts/{alert_id}`
- `POST /api/v1/alerts/{alert_id}/notes`
- `GET /api/v1/dashboard/overview`
- `GET /api/v1/dashboard/activity-trends`
- `GET /api/v1/dashboard/alert-summary`
- `GET /api/v1/computers` and `/api/v1/computers/{computer_id}`
- `GET /api/v1/users` and `/api/v1/users/{user_id}`
- `GET /api/v1/models`, `/api/v1/models/active`, `/api/v1/models/metrics`
- `GET /api/v1/reports/summary`, `/api/v1/reports/export`
- `GET /api/v1/audit-logs`

All administrator endpoints require `Authorization: Bearer <access_token>`.


## Contract notes (validation release)
**Batch / single upload response** (`POST /api/v1/activity/batch`, `POST /api/v1/activity`):
`{"accepted":true,"accepted_event_ids":[new ids],"duplicate_event_ids":[ids already stored],"acknowledged_event_ids":[new + duplicate],"duplicate_count":n}`.
Agents must treat `acknowledged_event_ids` as delivered. A batch is atomic: one invalid or foreign event rejects the whole request (403/422) and nothing is stored; agents isolate the offending event and resend the rest.
Timestamps: ISO-8601 with offset, normalised to UTC; up to `CLOCK_SKEW_TOLERANCE_SECONDS` (default 300) ahead of server time is accepted.
Agent tokens expire `AGENT_TOKEN_TTL_DAYS` after issue/rotation (401); revoke or rotate via `/api/v1/agents/{id}/status` or `/rotate-token`.

**Added endpoints / parameters (all additive):** `GET /api/v1/alerts/{id}/notes`; `notes` in alert detail; `GET /api/v1/dashboard/summary?days=`; `GET /api/v1/system/config` (read-only);
`GET /api/v1/activity/export` (CSV, audited); `total` in list responses; filters `start,end,q` (activity), `user_id,risk_level,predicted_class` (predictions), `q` (alerts), `action,actor,resource,start,end,offset` (audit logs); `days` and `by_event_type` on `GET /api/v1/users/{id}`.
**Audited actions:** ADMIN_LOGIN, ADMIN_LOGIN_FAILED, REGISTER, AGENT_STATUS, ROTATE_TOKEN, UPDATE_ALERT, ADD_ALERT_NOTE, REPORT_SUMMARY, REPORT_EXPORT, ACTIVITY_EXPORT.
**Authorization model:** one `ADMIN` role; every administrator can use every endpoint. Fine-grained RBAC is NOT implemented here.

## Detection (what is and is not machine learning)
With no `MODEL_PATH`, detection is a transparent **rules baseline** (per-event points, 0-100, not a probability). With a model, the model label is stored as `predicted_class`; labels listed in the metadata's `positive_labels` raise the score to at least `ALERT_MIN_SCORE`. **No trained model ships with this project.** Model failures never block ingestion (fallback to rules, logged).
