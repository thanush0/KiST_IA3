# Project Architecture

## Purpose
InsiderGuard AI is an authorized laboratory-computer monitoring and investigation-support prototype. It collects a constrained set of host telemetry, buffers it locally, submits it to a central API, and presents stored records and rule-based alerts to authorized administrators.

## Data flow
1. The Lab Agent enrolls using an out-of-band enrollment code.
2. The Central Server issues an agent identifier and bearer token.
3. The agent collects approved metadata, queues events in SQLite, and sends batches over the configured API.
4. The Central Server authenticates the agent, validates and stores events, computes transparent rule scores, and creates alerts when thresholds are met.
5. The Streamlit Administrator Dashboard authenticates to the Central Server and reads the central source of truth through `central_adapter.py`.

## Components
- Lab Agent: Python collectors, SQLite queue, HTTP client, platform installer scripts.
- Central Server: FastAPI, SQLAlchemy, database, agent/admin authentication, ingestion, rules engine, alerts, audit, reports.
- Administrator Dashboard: Streamlit pages and service adapter.

## Trust boundaries
Agent-to-server traffic crosses a network boundary and must use HTTPS in production. Agent enrollment codes must be provisioned out of band. Admin credentials and signing secrets must be managed as secrets, never committed to source control.

## Detection semantics
The default engine is a transparent rules baseline. Scores are rule points on a 0–100 scale and are not calibrated probabilities. Alerts require human investigation and must not trigger automatic disciplinary or punitive actions.
