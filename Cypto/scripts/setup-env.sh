#!/usr/bin/env bash
# Creates .env with freshly generated secrets (never overwrites an existing one).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$ROOT/.env"

if [ -f "$ENV_FILE" ]; then
  echo ".env already exists - leaving it untouched"
  exit 0
fi

rand() { head -c "$1" /dev/urandom | od -An -tx1 | tr -d ' \n'; }
PG_PASSWORD="$(rand 24)"
PG_PORT="${POSTGRES_PORT:-5433}"

umask 077
cat > "$ENV_FILE" <<EOF
ENVIRONMENT=development
SECRET_KEY=$(rand 48)
POSTGRES_PASSWORD=$PG_PASSWORD
POSTGRES_PORT=$PG_PORT
DATABASE_URL=postgresql+psycopg://proofpass:$PG_PASSWORD@127.0.0.1:$PG_PORT/proofpass
PUBLIC_ORIGIN=http://localhost:5173
EOF
echo "wrote $ENV_FILE"
