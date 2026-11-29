#!/bin/sh
# Stage 1 sign-off: prove the migration applies, matches the models,
# and can be rolled back and re-applied cleanly.
set -eu

step() { printf '\n==> %s\n' "$1"; }

step "1/5 alembic upgrade head"
alembic upgrade head

step "2/5 tables created"
python - <<'EOF'
import os
from sqlalchemy import create_engine, inspect
insp = inspect(create_engine(os.environ["DATABASE_URL"]))
tables = sorted(t for t in insp.get_table_names() if t != "alembic_version")
print(f"{len(tables)} tables: {', '.join(tables)}")
assert len(tables) == 12, f"expected 12 tables, found {len(tables)}"
EOF

step "3/5 alembic check (models vs. database: expect no differences)"
alembic check

step "4/5 alembic downgrade base"
alembic downgrade base

step "5/5 alembic upgrade head (again)"
alembic upgrade head

printf '\nAll checks passed: stage 1 schema is valid.\n'
