#!/bin/sh
set -eu
cd /app/backend
python - <<'PY'
import time
from app.database import engine
from sqlalchemy import text
for attempt in range(30):
    try:
        with engine.connect() as connection:
            connection.execute(text('SELECT 1'))
        break
    except Exception:
        if attempt == 29:
            raise
        time.sleep(2)
PY
alembic upgrade head
PYTHONPATH=/app/backend python /app/db/seed.py
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
