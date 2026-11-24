#!/usr/bin/env bash
# Create the database (if missing) and bring its tables up to date.
# Safe to run repeatedly: Alembic only applies migrations that haven't run yet.
set -euo pipefail

set -a
source .env
set +a

echo "Creating database ${MYSQL__DATABASE} (if missing)..."
mysql --host="$MYSQL__HOST" --port="$MYSQL__PORT" --user="$MYSQL__USER" --password="$MYSQL__PASSWORD" \
  -e "CREATE DATABASE IF NOT EXISTS \`$MYSQL__DATABASE\` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;"

echo "Applying migrations..."
uv run alembic upgrade head
echo "Database is up to date."
