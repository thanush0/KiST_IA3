# ProofPass v1.0.0 – Installation Guide

Follow these instructions to install, configure, and run ProofPass on a clean machine.

---

## 1. Prerequisites
- **Python 3.11+** (Conda environment recommended)
- **Node.js 22.12+ and npm** (the frontend lockfile uses Vite 8; Node 20.19+ is also supported by Vite, but Node 22.12+ is the recommended baseline).
- **PostgreSQL 15+**
- **Circom 2.1.6** (needed only when intentionally rebuilding the circuit artifacts; the supplied source archive already includes the current generated artifacts).

---

## 2. Clone & Environment Setup

```bash
cd ~
git clone <repository-url> ProofPass
cd ProofPass

# Copy environment template
cp .env.example .env
```

Edit `.env` with your PostgreSQL connection string and secrets:
```env
ENVIRONMENT=development
SECRET_KEY=<generate-with-openssl-rand-hex-32>
DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/proofpass
PUBLIC_ORIGIN=http://localhost:5173
MAIL_BACKEND=console
```

---

## 3. Install Backend Dependencies and Migrate the Database

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt

# Apply the complete migration chain, including revision 0007.
cd backend
python -m alembic -c ../database/alembic.ini upgrade head

# Create the first administrator through the server-side CLI.
python -m app.cli create-admin --email admin@proofpass.example --name "Platform Admin"
cd ..
```

Do not point this command at an existing production database until its backup, migration
review, maintenance window, and rollback plan are in place. The migration was generated
offline during this code review but has not been exercised against a live database here.

---

## 4. Install JavaScript Dependencies and Build the Frontend

The root package contains the Circom/snarkjs worker dependencies. The frontend has a separate
lockfile and dependency tree.

```bash
# From the repository root
npm ci
npm --prefix frontend ci
npm --prefix frontend run build
```

---

## 5. Running the Application

**Start Backend (FastAPI) in one terminal:**
```bash
cd backend
source ../.venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

**Start Frontend (Vite) in a second terminal:**
```bash
cd frontend
npm run dev
```
Open `http://localhost:5173` in your browser.


## 6. ZK Artifacts and Docker

The supplied archive includes `build/verification_key.json`, the circuit WASM and proving key,
and matching browser copies under `frontend/public/zk/`. The application can use these existing
artifacts after dependencies and environment configuration are installed.

Only rebuild them when the circuit source or compiler inputs have deliberately changed:

```bash
# From the repository root; requires Circom 2.1.6 and root npm dependencies
npm run build:circuit
```

The build script uses the project's development trusted setup. It is not a production
multi-party ceremony and is not safe for issuing real-world credentials. Do not regenerate
artifacts merely as a routine installation step.

For Docker, first configure `.env` from `.env.example` with a strong `SECRET_KEY`,
`POSTGRES_PASSWORD`, SMTP settings and the correct public origin, then validate the Compose
configuration and review deployment/security requirements before bringing up the app profile.
