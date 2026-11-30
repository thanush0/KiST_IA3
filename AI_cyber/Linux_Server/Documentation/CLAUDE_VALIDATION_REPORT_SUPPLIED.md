# InsiderGuard AI - Complete Validation, Security Audit and Integration Test Report

Scope: Lab Agent (`insiderguard_ai_universal_installer.zip`), Central Server (`insiderguard_central_server.zip`), Administrator System (`insiderguard_admin.zip`). Data: synthetic only. Date: 2026-11-16.
Terminology: **Implemented** (code exists) / **Tested** (automated test or executed run) / **Partially tested** / **Simulated** / **Mocked** / **Not implemented** / **Blocked by environment**.

## 1. Executive summary
As delivered, the three packages did **not** form a working system. The Admin dashboard could not talk to the Central Server at all (login returned 404; 16 of 18 admin routes 404), because it shipped its own incompatible backend and database. The Agent→Server path had several delivery-contract defects (lost-ack deadlock, one bad event blocking a queue forever, zero clock-skew tolerance), and no alert could ever be produced from real agent telemetry.
After repair, a controlled end-to-end run (real Lab Agent code → real Central Server → real dashboard pages) passes 28/28 steps, and all automated suites pass. Detection is a **rules baseline only; no ML model, dataset or metrics exist**. The system is a **working prototype, not production-ready** (see section 21).

## 2. Environment and method
Python 3.13 in an isolated Linux container; separate virtualenvs for each component. Originals were backed up before any change; all changes are in repaired copies. Server runs used temporary databases. Not available here: Windows, macOS, systemd, launchd, a browser-driven UI session, real USB hardware.

## 3. Package inventory
- Lab Agent: collectors (system, network, system_activity, login, USB, optional file monitor), SQLite offline queue, httpx client, installers for Windows/Linux/macOS.
- Central Server: FastAPI + SQLAlchemy, `/api/v1`, hashed agent tokens, HMAC admin tokens, rule engine, optional joblib adapter.
- Admin: Streamlit dashboard (11 pages) plus its **own** FastAPI backend/DB (standalone).

## 4. Architecture verification
Required: Lab Agent → Central Server → Admin. Found: Agent → Central Server worked (after fixes); Admin → *its own* backend (a second, parallel source of truth, unreachable by agents). **Repair:** `IG_BACKEND_MODE=central` + `services/central_adapter.py` makes the dashboard read the Central Server (authoritative). `standalone` stays the default for backward compatibility and is labelled in the sidebar as "not connected to the Central Server". Recommendation: remove the standalone backend before production.

## 5. API contract validation
Verified by executable probes and tests. Agent contract now: enrollment (`X-Enrollment-Code`), heartbeat, batch with `acknowledged_event_ids` (new + duplicate), `duplicate_event_ids`, `accepted_event_ids`; `agent_id`/`computer_id` ownership enforced (403). Admin contract: all list/detail endpoints return 200; additive endpoints documented in `server/API_ENDPOINTS.md` and `lab/.../docs/API_CONTRACT.md`. A mismatched event rejects its whole batch by design; the agent isolates and quarantines it.

## 6. Database consistency
Server: timezone handling unified through a `UTCDateTime` type (fixes HTTP 500 on `GET /agents`); additive migration `ensure_schema()` for `token_issued_at`; duplicate-event race handled by retrying on `IntegrityError`. Known: re-enrolling the same hostname creates a new agent row (not fixed; documented). Admin standalone DB: offset timestamps are now converted to UTC rather than relabelled.

## 7. Detection and ML honesty
- Detection is a transparent rules engine; scores are 0-100 rule points, **not probabilities**.
- **No trained model ships in any package.** No dataset. The Admin `train_models.py` is incompatible with the Central Server's per-event feature contract, so it cannot produce a model Central can use.
- The ML adapter was hardened (SHA-256 pin, required metadata with `feature_names`, fallback to rules on any failure) and tested **mechanically only** with a toy tree on synthetic separable data. This demonstrates plumbing, not detection quality.
- `/models/metrics` returns evaluation metrics only if present in model metadata; otherwise none. The dashboard states "no evaluation metrics".
- `train_models.py`: model selection now uses cross-validation on the training split (previously hold-out F1, giving an optimistic estimate). No metrics were fabricated or run on real data.

## 8. Functional test results (exact)
| Suite | Command | Baseline (original) | Final |
|---|---|---|---|
| Lab Agent | `pytest -q` in `lab/InsiderGuardAI` | 3 tests | **37 passed** |
| Central Server | `pytest -q` in `server` | 7 tests (and they wiped the default DB) | **35 passed** |
| Admin | `pytest -q` in `admin/insiderguard_admin` | 37 tests | **47 passed** |
| Cross-component | `python integration/e2e_full.py` | not possible (404) | **28 PASS / 0 FAIL** |
Original tests were not edited (`test_server.py` is byte-identical). On the original code, 20 of the new lab tests and the new Admin tz test fail, i.e. they detect the defects. 1 harmless warning in server/admin runs.

## 9. End-to-end workflow
`integration/e2e_full.py` (real uvicorn server, throw-away DB, real agent via `main.py --once`, dashboard pages via Streamlit `AppTest`). Verified: health; enrollment refused without code; enrollment + 0600 credentials; real collection; delivery and queue drain; alert generated (synthetic LOGIN_ACTIVITY, 6 failures → MEDIUM, score 35); dashboard login, overview, computers, activity, threat detection, alerts; status change and note persisted; CSV and PDF report; audit log; invalid token; server unreachable; revoked agent (events stay queued, no loss); server down (agent buffers, exits cleanly).
**Caveat:** the dashboard steps drive pages through Streamlit's test harness and service layer; no real browser session was clicked. The 23-step prompt workflow is covered by steps 1-24 of the harness; steps requiring real hardware/other OSes are not.

## 10. Defect register
**Critical**
- C1 Admin cannot reach Central Server (two incompatible backends). *Fixed via adapter (opt-in mode).*
- C2 Server tests `drop_all` on the default `./data` DB; README claimed in-memory. *Fixed (isolated conftest).*

**High** (all fixed unless noted)
- H1 Lost-ack deadlock (duplicates never acknowledged). H2 One poison event blocks queue forever. H3 No clock-skew tolerance rejects whole batches. H4 `GET /agents` HTTP 500. H5 No alert possible from real telemetry (max rule score 35 < threshold 40). H6 Model without metadata / failing predict makes ingestion 500. H7 Windows launcher broken (literal `\r\n`). H8 Agent crashes at first start if server down. H9 Agent sent no enrollment code. H10 `--no-service` still wrote systemd unit and crashed.
- H11 Linux script install: default `./data` paths fail under `ProtectSystem=strict`; `.env` copied world-readable. *Scripts rewritten; static analysis only, runtime BLOCKED (no systemd).*

**Medium**
- Fixed: agent token TTL not enforced; notes not retrievable; login/report not audited; open enrollment default and usable placeholder secrets; weak SECRET_KEY accepted (now fail-closed); wrong user attribution under service accounts; constant pseudonym salt (now `USER_ID_SALT`); Linux USB detection non-functional / macOS internal volumes; Admin timestamp relabelling; hold-out model selection bias; plist label/script inconsistencies.
- Not fixed: duplicate agent rows on re-enrollment; port 8000 default for both backends and `https://127.0.0.1:8443` agent default vs README `http:8000` (documented; no TLS path provided).

**Low**
- Queue/credential file permissions (fixed); unused event validator (now wired), unused aggregator (left, pass-through) and `heartbeat_interval`; unpinned requirements and `pytest` in production requirements (not fixed); unbounded rate-limit buckets (fixed).

## 11. Repairs summary
See the changed files in the three repaired packages; every code repair has a regression test (Lab `test_delivery_contract.py`, `test_collectors_and_privacy.py`, `test_installer.py`, `test_queue.py`; Server `test_regressions.py`, `test_ml_adapter.py`, `conftest.py`; Admin `test_regressions_and_central.py`).

## 12. Security audit
- Positive: agent tokens hashed at rest; constant-structure Bearer auth; rate limiting; CORS configured; CSV formula-injection guard; LIKE escaping; startup refuses weak secrets; model file hash-pinned (joblib/pickle can execute code).
- bandit: Low findings only (subprocess use, false-positive "password" strings, try/except-pass). pip-audit of installed environments: no known vulnerabilities (requirements files are unpinned ranges, so the requirement files themselves could not be audited).
- Remaining: single ADMIN role; admin tokens cannot be revoked; TLS not enforced by agent (warning only); enrollment is open if no secret is configured (warning logged); no lockout beyond rate limiting; no penetration test performed.

## 13. RBAC
Central Server: **one ADMIN role; no fine-grained authorization - NOT IMPLEMENTED.** Anonymous access is rejected (tested). Dashboard permissions in central mode are UI gating only. Standalone mode has its own roles (not connected to Central).

## 14. Privacy audit
File monitor disabled by default and emits counts only (no names/content; tested). Login monitor emits counts only. Network metrics labelled host-wide. USB events omit mount paths. User IDs are salted SHA-256 pseudonyms; the salt must be set and shared deliberately. Regex scan of collector metadata found no prohibited data classes. Limitation: pseudonymisation with a shared salt is reversible by dictionary attack on known usernames.

## 15. Installation validation
Linux: installer logic tested in unit tests; `--no-service` executed (exit 0, no unit/user created, `.env` mode 600). Windows (schtasks), macOS (launchd), systemd service start: **Blocked by environment**; shell scripts pass `bash -n`; PowerShell scripts not parsed. Windows/macOS login monitoring is not implemented (reports zero counts with `supported_source_count: 0`).

## 16. Offline queue and resilience
Tested: local buffering when server is down, drain after recovery, lost-ack resend, quarantine of rejected events, 401 handling with credential reload, revoked agent retains events.

## 17. Alert investigation and reporting
Tested: alert list/filter/detail, status and assignment updates, notes (GET added), history, CSV/PDF/JSON reports, audit entries for report/export actions.

## 18. Performance
Not measured. No load testing was performed; batch limit 100 is enforced.

## 19. Documentation
Updated: server `.env.example` (no usable placeholder secrets; new variables), README, `API_ENDPOINTS.md`; lab README and `API_CONTRACT.md`; Admin README (backend modes); `integration/README.md`.

## 20. Limitations / not done
No trained ML model or metrics; behaviour analysis, user/computer management and config editing unavailable in central mode; Windows/macOS/systemd/launchd runtime tests; real USB hardware; real browser UI test; TLS enforcement; admin token revocation; server-side RBAC; dependency pinning.

## 21. Production readiness
**Not production-ready.** A working prototype in a controlled, synthetic, single-host test. Before production: TLS and reverse proxy, real RBAC, pinned/audited dependencies, retire the standalone backend, OS-level installation testing, a real labelled dataset with a validated model pipeline (or clearly keep rules-only), load and penetration testing.

## 22. Final scorecard
| Validation area | Status | Evidence | Issues found | Remaining work |
|---|---|---|---|---|
| Lab Agent | PASS | 37 tests, E2E | contract/retry defects (fixed) | none blocking |
| Central Server | PASS | 35 tests, E2E | 500s, ack, auth gaps (fixed) | RBAC, TLS |
| Admin Dashboard | PARTIAL | 47 tests, E2E via test harness | Not connected to Central by default | central mode default; real browser test |
| Registration | PASS | E2E steps 2-3, tests | no enrollment code sent (fixed) | duplicate rows on re-enroll |
| Authentication | PARTIAL | tests: tokens, TTL, revoke, rotate | weak secrets accepted (fixed) | admin token revocation, lockout |
| Heartbeat | PASS | tests, E2E | none open | none |
| Ingestion | PASS | tests, E2E | ack/skew/poison event (fixed) | load test |
| Offline queue | PASS | tests, E2E steps 23-24 | deadlock (fixed) | none |
| Event validation | PASS | tests | validator unused (wired) | none |
| DB persistence | PASS | tests, E2E | tz 500 (fixed) | migrations framework |
| Detection engine | PARTIAL | tests, E2E alert | threshold unreachable (fixed) | rules not validated against real data |
| ML integration | PARTIAL | mechanics test on toy model | none shipped; fail-open handling fixed | no real model/dataset/metrics |
| Alert generation | PASS | E2E step 5 | none open | tuning |
| Alert investigation | PASS | tests, E2E | notes GET missing (fixed) | none |
| Dashboard integration | PARTIAL | E2E in central mode | default mode is standalone | make central default |
| RBAC | NOT IMPLEMENTED | single ADMIN role | n/a | design and implement |
| Reporting | PASS | CSV/PDF/JSON in E2E | unaudited (fixed) | none |
| Audit logging | PASS | tests, E2E | login/report unaudited (fixed) | tamper protection |
| Privacy | PARTIAL | tests, regex scan | constant salt (fixed) | salt mgmt, DPIA |
| Security | PARTIAL | bandit, pip-audit, tests | see section 12 | pen test, TLS |
| Linux installation | PARTIAL | unit tests, `--no-service` run | script path/perm defects (fixed) | systemd runtime BLOCKED |
| Windows installation | BLOCKED | code review, launcher unit test | launcher bug (fixed) | run on Windows |
| macOS installation | BLOCKED | code review, `bash -n` | label inconsistency (fixed) | run on macOS |
| E2E integration | PASS | 28/28 harness | Admin unreachable originally (fixed) | real browser, multi-host run |
