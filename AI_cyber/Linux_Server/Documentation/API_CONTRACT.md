# API Contract Summary

The Central Server is the authoritative API. Full endpoint documentation is in `Central_Server/API_ENDPOINTS.md` and the Lab Agent contract is in `Lab_Agent/InsiderGuardAI/docs/API_CONTRACT.md`.

| Operation | Method | Endpoint | Authentication |
|---|---|---|---|
| Health | GET | `/health` | None |
| Admin login | POST | `/api/v1/auth/login` | Username/password |
| Agent enrollment | POST | `/api/v1/agents/register` | `X-Enrollment-Code` when configured |
| Agent heartbeat | POST | `/api/v1/agents/heartbeat` | Agent bearer token |
| Batch event ingestion | POST | `/api/v1/activity/batch` | Agent bearer token |
| List agents/computers | GET | `/api/v1/agents` or `/api/v1/computers` | Admin bearer token |
| Activity | GET | `/api/v1/activity` | Admin bearer token |
| Alerts | GET | `/api/v1/alerts` | Admin bearer token |
| Audit | GET | `/api/v1/audit-logs` | Admin bearer token |

Use the OpenAPI document at `/openapi.json` from the running server as the authoritative machine-readable contract. Do not assume unsupported dashboard operations are available; the adapter returns explicit unavailable responses for missing Central Server capabilities.
