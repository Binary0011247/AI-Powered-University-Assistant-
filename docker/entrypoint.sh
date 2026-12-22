#!/bin/sh
set -eu

echo "CampusGuard entrypoint: waiting for PostgreSQL..."
python - <<'PY'
import os
import time

import psycopg

host = os.environ.get("POSTGRES_HOST", "postgres")
port = int(os.environ.get("POSTGRES_PORT", "5432"))
dbname = os.environ.get("POSTGRES_DB", "campusguard")
user = os.environ.get("POSTGRES_USER", "campusguard")
password = os.environ.get("POSTGRES_PASSWORD", "campusguard_dev_only")

for attempt in range(30):
    try:
        with psycopg.connect(
            host=host, port=port, dbname=dbname, user=user, password=password, connect_timeout=3
        ):
            print("PostgreSQL is ready.")
            break
    except Exception as exc:  # noqa: BLE001
        print(f"PostgreSQL not ready ({attempt + 1}/30): {exc}")
        time.sleep(2)
else:
    raise SystemExit("PostgreSQL did not become ready in time.")
PY

if [ -f /app/alembic.ini ]; then
  echo "Running Alembic migrations..."
  alembic upgrade head
fi

if [ "${SEED_ON_START:-false}" = "true" ]; then
  echo "Seeding synthetic data if the database is empty..."
  python -m data.generator.cli --seed "${RANDOM_SEED:-42}" --students "${STUDENT_COUNT:-750}" --load --if-empty
fi

echo "Waiting for Qdrant and indexing documents..."
python - <<'PY'
import os
import time

from qdrant_client import QdrantClient

host = os.environ.get("QDRANT_HOST", "qdrant")
port = int(os.environ.get("QDRANT_PORT", "6333"))
for attempt in range(30):
    try:
        client = QdrantClient(host=host, port=port)
        client.get_collections()
        print("Qdrant is ready.")
        break
    except Exception as exc:  # noqa: BLE001
        print(f"Qdrant not ready ({attempt + 1}/30): {exc}")
        time.sleep(2)
else:
    raise SystemExit("Qdrant did not become ready in time.")
PY
python -m app.rag.index

exec "$@"
