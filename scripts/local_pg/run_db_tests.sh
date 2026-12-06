#!/usr/bin/env bash
# Runs the migrations, seed and pgTAP RLS tests on a throwaway plain Postgres
# database. Needs a local Postgres with the pgvector and pgTAP extensions.
# Usage: scripts/local_pg/run_db_tests.sh [database_name]
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$here/../.."
db="${1:-property_ops_test}"
psql_q() { psql -v ON_ERROR_STOP=1 -X -q "$@"; }

dropdb --if-exists "$db"
createdb "$db"
psql_q -d "$db" -f "$here/supabase_shim.sql"
for f in "$root"/supabase/migrations/*.sql; do
  echo "migration: $(basename "$f")"
  psql_q -d "$db" -f "$f"
done
echo "seed: supabase/seed.sql"
psql_q -d "$db" -f "$root/supabase/seed.sql"

for t in "$root"/supabase/tests/*.sql; do
  echo "test: $(basename "$t")"
  out="$(psql -X -q -t -A -d "$db" -f "$t" 2>&1)"
  echo "$out"
  if echo "$out" | grep -qE '^not ok|Looks like you failed|ERROR'; then
    echo "FAILED: $(basename "$t")"; exit 1
  fi
done
echo "All database tests passed."
