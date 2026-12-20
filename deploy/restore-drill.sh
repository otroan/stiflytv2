#!/usr/bin/env bash
# A drill of putting the copies back, as after losing the server: the newest copies are fetched from the bucket (not
# the disk), put back on a database of its own (stiflyt2_drill, made anew from nothing), and what they hold is
# compared with the real one. Nothing of the real one is touched. Then the drill's database is taken away.
#   deploy/restore-drill.sh [--day]      # --day: the copies of the day (every three hours), not the night's
# Says what it found in var/log/drill.log. Meant to be run every quarter, and after a large change to the tables.
set -u
cd "$(dirname "$0")/.." || exit 1
db=stiflyt2_drill dir=var/drill
mkdir -p var/log "$dir"
exec > >(tee -a var/log/drill.log) 2>&1
echo "== $(date -u +%FT%TZ) restore drill ${1:-}"
real=$(sed -n 's/^STIFLYT2_API_DSN=//p' .env | grep -o 'dbname=[^ "'"'"']*' | cut -d= -f2)
real=${real:-stiflyt2}
template=$(sed -n 's/^STIFLYT2_TEST_TEMPLATE=//p' .env | tr -d "\"'")
rm -f "$dir"/*.dump
mapfile -t copies < <(.venv/bin/stiflyt2 files fetch-copies --to "$dir" ${1:-} 2>&1)
printf 'fetched from the bucket: %s\n' "${copies[@]}"
overlay=$(printf '%s\n' "${copies[@]}" | grep '/overlay-' | head -1) tool=$(printf '%s\n' "${copies[@]}" | grep '/tool-' | head -1)
[ -f "$overlay" ] && [ -f "$tool" ] || { echo "FAILED: the copies did not come"; exit 1; }

dropdb --if-exists "$db"
createdb ${template:+-T "$template"} "$db" || { echo "FAILED: no database for the drill"; exit 1; }
psql -X -q -d "$db" -f db/bootstrap.sql > /dev/null 2>&1
for track in alembic domain; do
    STIFLYT2_MIGRATE_URL="postgresql+psycopg:///$db" .venv/bin/alembic -n "$track" upgrade head 2>&1 | tail -1
done
export STIFLYT2_MIGRATE_URL="postgresql+psycopg:///$db"
ok=1
.venv/bin/stiflyt2 overlay restore "$overlay" --database "$db" --to "$dir" --yes || ok=0
.venv/bin/stiflyt2 overlay restore "$tool" --database "$db" --to "$dir" --yes || ok=0
unset STIFLYT2_MIGRATE_URL

count() { psql -X -q -At -d "$1" -c "SELECT
    (SELECT count(*) FROM core.route WHERE status = 'active'), (SELECT count(*) FROM core.place WHERE status = 'confirmed'),
    (SELECT count(*) FROM core.edge WHERE status = 'active'), (SELECT count(*) FROM history.event),
    (SELECT count(*) FROM ops.report), (SELECT count(*) FROM ops.photo), (SELECT count(*) FROM ops.entry),
    (SELECT count(*) FROM access.person)"; }
put_back=$(count "$db") now=$(count "$real")
echo "routes|places|stretches|changes|reports|photos|issues|people"
echo "put back: $put_back"
echo "real now: $now (what was changed since the copy was made comes on top)"
dropdb --if-exists "$db"
rm -f "$dir"/*.dump "$dir"/*.list
if [ $ok = 1 ] && [ -n "$put_back" ]; then echo "drill done: the copies could be put back"; else echo "FAILED: see above"; exit 1; fi
