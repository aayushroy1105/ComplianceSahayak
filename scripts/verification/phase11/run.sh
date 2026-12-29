#!/usr/bin/env bash
# Local pilot. Every PostgreSQL operation uses a cluster created here.
set -euo pipefail
umask 077
script_dir="$(cd "$(dirname "$0")" && pwd)"
export P6_REPO="$(cd "$script_dir/../../.." && pwd)"
export P6_PY="$P6_REPO/apps/backend/venv/bin/python"
export PYTHONPATH="$script_dir:$P6_REPO/apps/backend" PYTHONDONTWRITEBYTECODE=1
export P6_SCRATCH="$(mktemp -d /tmp/compliance-pilot.XXXXXX)"
export PATH="${PILOT_PG_BIN:-/opt/homebrew/opt/postgresql@14/bin}:$PATH"
export ENVIRONMENT=development POSTGRES_SERVER=127.0.0.1 POSTGRES_USER=pilot_owner POSTGRES_DB=corpus_pass2_shadow
export REMEDIATION_REVIEW_ENABLED=true SHADOW_EVALUATION_ENABLED=true DEBUG=false MOCK_AI=false
export AI_SERVICE_URL=http://127.0.0.1:1
export UPLOAD_DIR="$P6_SCRATCH/uploads" COMPLIANCESAHAYAK_LEGAL_SOURCE_STORE="$P6_SCRATCH/artifacts"
export SHADOW_MAPPING_PATH="$P6_REPO/docs/architecture/phase8/RULE_CANDIDATE_MAPPING.json"
export SHADOW_MAPPING_SHA256="$(shasum -a 256 "$SHADOW_MAPPING_PATH" | cut -d ' ' -f1)"
package="${PILOT_PACKAGE:-$P6_REPO/local/legal-sources/ComplianceSahayak_Legal_Rulebook_Package}"
staging="${PILOT_STAGING:-$P6_REPO/local/legal-sources/ComplianceSahayak_Legal_Rulebook_Import_Staging_Pass1_1}"
pid=
cleanup() {
  if [[ -n "$pid" ]]; then kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; fi
  pg_ctl -D "$P6_SCRATCH/pg" -m fast -w stop >/dev/null 2>&1 || true
  rm -rf -- "$P6_SCRATCH"
}
trap cleanup EXIT
cd "$P6_SCRATCH"
read -r POSTGRES_PORT P6_API_PORT < <("$P6_PY" -c 'import socket; s=[socket.socket(),socket.socket()]; [x.bind(("127.0.0.1",0)) for x in s]; print(*(x.getsockname()[1] for x in s))')
[[ "$POSTGRES_PORT" -ge 49152 && "$P6_API_PORT" -ge 49152 ]]
export POSTGRES_PORT P6_API_PORT P6_API="http://127.0.0.1:$P6_API_PORT/api/v1"
random_secret() { "$P6_PY" -c 'import secrets; print(secrets.token_urlsafe(32))'; }
export POSTGRES_PASSWORD="$(random_secret)" SECRET_KEY="$(random_secret)" P6_PASSWORD="$(random_secret)"
export PGPASSWORD="$POSTGRES_PASSWORD"
printf '%s\n' "$POSTGRES_PASSWORD" > pg-password
initdb -D "$P6_SCRATCH/pg" --username="$POSTGRES_USER" --pwfile=pg-password --auth=scram-sha-256 > init.log
rm pg-password
pg_ctl -D "$P6_SCRATCH/pg" -l postgres.log -o "-h 127.0.0.1 -p $POSTGRES_PORT -k $P6_SCRATCH" -w start >/dev/null
pg=(-h 127.0.0.1 -p "$POSTGRES_PORT" -U "$POSTGRES_USER")
createdb "${pg[@]}" "$POSTGRES_DB"
psql "${pg[@]}" -d "$POSTGRES_DB" -c "COMMENT ON DATABASE corpus_pass2_shadow IS 'ComplianceSahayak disposable legal corpus';" >/dev/null
"$P6_PY" -m alembic -c "$P6_REPO/apps/backend/alembic.ini" upgrade head > migration.log 2>&1
dsn="$("$P6_PY" -c 'from app.core.config import settings; from sqlalchemy.engine import make_url; print(make_url(settings.SYNC_SQLALCHEMY_DATABASE_URI).set(drivername="postgresql+psycopg2").render_as_string(hide_password=False))')"
"$P6_PY" -m app.services.legal_corpus_import --database-url "$dsn" --actor phase11-disposable --package "$package" --zip "${package}_CLEAN.zip" --staging "$staging" --store "$COMPLIANCESAHAYAK_LEGAL_SOURCE_STORE" > import.log
"$P6_PY" "$script_dir/seed.py"
"$P6_PY" -m uvicorn net_app:app --host 127.0.0.1 --port "$P6_API_PORT" --workers 2 --no-access-log > api.log 2>&1 &
pid=$!
for i in {1..80}; do curl -fsS "$P6_API/health" >/dev/null 2>&1 && break; sleep .1; done
curl -fsS "$P6_API/health" >/dev/null
ps -o pid=,ppid=,rss=,%cpu= -p "$pid" $(pgrep -P "$pid" || true)
"$P6_PY" "$script_dir/http_acceptance.py"
ps -o pid=,ppid=,rss=,%cpu= -p "$pid" $(pgrep -P "$pid" || true)
