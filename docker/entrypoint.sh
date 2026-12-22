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

exec "$@"
