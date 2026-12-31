#!/usr/bin/env bash
# A practice copy: a database of its own, made from the real one, and a service of its own on 127.0.0.1:8110, for
# people to try things in. Nothing changed there reaches the real routes, and it says on every page what it is.
#
# People do not go to it. Those who have the feature `practice` in the real one are offered "Practise in a copy" in
# the pages they know; what their pages or their assistant then ask is sent on here by the real service, which says
# who is asking (`stiflyt2/practice.py`). So it needs no address, proxy or sign-in of its own, and listens on this
# machine only. An assistant practises at <the real address>/practice/mcp.
#
#   deploy/practice.sh make                        make the copy anew from the real database as it is now
#   deploy/practice.sh start|stop|restart|status
#   deploy/practice.sh cli <stiflyt2 arguments>    the command line on the practice copy: who may use it, tokens
#
# What is in it: the routes, places, signs, issues, reports and people as they are in the real one at that moment,
# with Turrutebasen, the mapped paths and roads, the place names and OpenStreetMap as indexed there. Left out, as
# too large to keep twice: the heritage sites, the property map and the walk network; the planner, the trips and
# who owns the ground are therefore switched off in it. The photos are the real ones' files, shared (linked, not
# copied) and never changed; a photo added in practice is kept apart.
#
# Who practises as an editor: the e-mail addresses in var/practice/editors, one a line, of people listed in the
# real one. Everybody else is in the copy as they are in the real one.
#
# Its own settings are in var/practice/env, made the first time (what differs from .env), and the word it shares
# with the real service in var/practice/key: with that word the real service is taken at its word for who asks.
#
# Making it anew takes back everything done in it. After a migration of the real database, make it anew.
set -u
cd "$(dirname "$0")/.." || exit 1
db=stiflyt2_practice dir=var/practice port=8110
pidfile=var/run/practice.pid
mkdir -p var/log var/run "$dir"

running() { [ -f "$pidfile" ] && kill -0 "$(cat "$pidfile")" 2>/dev/null; }
unit=stiflyt2-practice
by_systemd() { systemctl is-enabled --quiet "$unit" 2>/dev/null; }

# The practice copy's settings over the checkout's own: what the service and the command line read.
in_practice() {
    set -a
    # shellcheck disable=SC1091
    . "$dir/env"
    set +a
    STIFLYT2_PRACTICE=$(cat "$dir/made")
    STIFLYT2_PRACTICE_KEY=$(cat "$dir/key")
    export STIFLYT2_PRACTICE STIFLYT2_PRACTICE_KEY STIFLYT2_MIGRATE_URL="postgresql+psycopg:///$db"
}

keyed() {
    [ -f "$dir/env" ] && [ -f "$dir/made" ] || { echo "no practice copy is made yet: deploy/practice.sh make"; exit 1; }
    # The word shared with the real service, which reads it from the same file: made once, read by nobody else.
    [ -s "$dir/key" ] || ( umask 077; .venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(48))' > "$dir/key" )
}

# In the foreground, for the systemd unit stiflyt2-practice.
run() { keyed; in_practice; exec .venv/bin/uvicorn stiflyt2.api.app:app --host 127.0.0.1 --port "$port"; }

start() {
    if by_systemd; then keyed; sudo -n systemctl start "$unit" && echo "started by systemd"; return; fi
    if running; then echo "already running, pid $(cat "$pidfile")"; return; fi
    keyed
    (
        in_practice
        nohup .venv/bin/uvicorn stiflyt2.api.app:app --host 127.0.0.1 --port "$port" >> var/log/practice.log 2>&1 < /dev/null &
        echo $! > "$pidfile"
    )
    echo "started, pid $(cat "$pidfile")"
}

stop() {
    if by_systemd; then sudo -n systemctl stop "$unit"; return; fi
    if running; then kill "$(cat "$pidfile")"; fi
    rm -f "$pidfile"
}

sql() { psql -X -q -v ON_ERROR_STOP=1 -d "$db" "$@"; }

make() {
    set -e -o pipefail
    stop
    real=$(sed -n 's/^STIFLYT2_API_DSN=//p' .env | grep -o 'dbname=[^ "'"'"']*' | cut -d= -f2)
    real=${real:-stiflyt2}
    template=$(sed -n 's/^STIFLYT2_TEST_TEMPLATE=//p' .env | tr -d "\"'")
    echo "== $(date -u +%FT%TZ) making $db from $real"
    dropdb --if-exists "$db" 2> /dev/null
    createdb ${template:+-T "$template"} "$db"
    sql -f db/bootstrap.sql 2> /dev/null
    for track in alembic domain; do
        STIFLYT2_MIGRATE_URL="postgresql+psycopg:///$db" .venv/bin/alembic -n "$track" upgrade head 2>&1 | tail -1
    done

    echo "the index of the sources (without heritage sites and the property map)"
    { echo "SET ROLE stiflyt2_import;"
      pg_dump --role=stiflyt2_import --no-owner --clean --if-exists -t 'source_index.*' \
          --exclude-table-data=source_index.heritage --exclude-table-data=source_index.parcel -d "$real"
    } | sql > /dev/null
    echo "which deliveries are in use, and the heights along the routes"
    { echo "SET ROLE stiflyt2_owner;"
      pg_dump --role=stiflyt2_owner --data-only -t import_control.active_snapshot -t import_control.check_log \
          -t import_control.activation_log -t height.profile -d "$real"
    } | sql > /dev/null

    echo "the routes and places, and what is kept beside them, as they are now"
    rm -rf "$dir/from-real" "$dir/before"
    mkdir -p "$dir/from-real" "$dir/before"
    env -u STIFLYT2_MIGRATE_URL .venv/bin/stiflyt2 overlay backup --to "$dir/from-real" > /dev/null
    for kind in overlay tool; do
        STIFLYT2_MIGRATE_URL="postgresql+psycopg:///$db" .venv/bin/stiflyt2 overlay restore "$dir"/from-real/"$kind"-*.dump \
            --database "$db" --yes --to "$dir/before" | grep "^put back"
    done
    rm -rf "$dir/from-real" "$dir/before"

    # In practice: nothing to plan with or to ask the property register; the real one's feedback is not practice's, nor the
    # people to ask in the associations;
    # and those who are to practise as editors are editors.
    touch "$dir/editors"
    sql -v editors="$(grep -v '^ *#' "$dir/editors" | tr -d ' ' | grep . | paste -sd, -)" <<'SQL'
SET ROLE stiflyt2_owner;
INSERT INTO access.feature (key, state, by)
SELECT k, 'off', 'the practice copy' FROM unnest(ARRAY['planner', 'trips', 'landowners']) k
ON CONFLICT (key) DO UPDATE SET state = 'off', by = 'the practice copy';
DELETE FROM access.person_feature WHERE feature IN ('planner', 'trips', 'landowners');
DELETE FROM feedback.entry;
DELETE FROM ops.association_contact;
UPDATE access.person SET role = 'editor' WHERE email = ANY(string_to_array(lower(:'editors'), ','));
SELECT 'practising as editors: ' || coalesce(string_agg(name, ', ' ORDER BY name), 'nobody named in var/practice/editors')
FROM access.person WHERE email = ANY(string_to_array(lower(:'editors'), ','));
SQL

    # The photos: the real ones' files, linked and not copied. They are never changed, so the two can share them.
    rm -rf "$dir/photos"
    if [ -d var/photos ]; then cp -al var/photos "$dir/photos"; else mkdir -p "$dir/photos"; fi
    mkdir -p "$dir/tracks" "$dir/documents"

    # Settings added since a copy's settings were first written: each to its own place, apart from the real one's.
    if [ -f "$dir/env" ]; then
        grep -q '^STIFLYT2_DOCUMENTS_DIR=' "$dir/env" || echo "STIFLYT2_DOCUMENTS_DIR=\"$dir/documents\"" >> "$dir/env"
        grep -q '^STIFLYT2_TRAILBASE_DIR=' "$dir/env" || echo "STIFLYT2_TRAILBASE_DIR=\"$dir/trailbase\"" >> "$dir/env"
    fi
    if [ ! -f "$dir/env" ]; then
        ( umask 077
          { echo "# The practice copy's own settings: what differs from the checkout's .env. Read by deploy/practice.sh."
            echo "STIFLYT2_API_DSN=$(sed -n 's/^STIFLYT2_API_DSN=//p' .env | sed "s/dbname=[^ \"']*/dbname=$db/")"
            echo "STIFLYT2_PHOTOS_DIR=\"$dir/photos\""
            echo "STIFLYT2_TRACKS_DIR=\"$dir/tracks\""
            echo "STIFLYT2_DOCUMENTS_DIR=\"$dir/documents\""
            echo "STIFLYT2_TRAILBASE_DIR=\"$dir/trailbase\""
            echo "# Nothing of the real one's reaches out from here: no property register, no alerts, no bucket."
            echo "STIFLYT2_MATRIKKEL_USERNAME=\"\""
            echo "STIFLYT2_MATRIKKEL_PASSWORD=\"\""
            echo "STIFLYT2_ALERT_TO=\"\""
            echo "STIFLYT2_ALERT_URL=\"\""
            echo "STIFLYT2_S3_BUCKET=\"\""
          } > "$dir/env" )
        echo "settings written to $dir/env"
    fi
    date -u +%F > "$dir/made"
    set +e
    start
}

case "${1:-}" in
    make) make ;;
    start) start ;;
    stop) stop ;;
    restart) if by_systemd; then sudo -n systemctl restart "$unit" && echo "started again by systemd"; else stop; sleep 1; start; fi ;;
    status) if by_systemd; then
                if systemctl is-active --quiet "$unit"; then echo "running, pid $(systemctl show -p MainPID --value "$unit"), made $(cat "$dir/made" 2>/dev/null) (systemd)"; else echo "not running (systemd)"; exit 1; fi
            elif running; then echo "running, pid $(cat "$pidfile"), made $(cat "$dir/made" 2>/dev/null)"; else echo "not running"; exit 1; fi ;;
    run) run ;;
    cli) shift; ( in_practice; .venv/bin/stiflyt2 "$@" ) ;;
    *) echo "usage: $0 make|start|stop|restart|status|run|cli <stiflyt2 arguments>"; exit 2 ;;
esac
