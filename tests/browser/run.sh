#!/usr/bin/env bash
# The browser check against a viewer on the test database, on the server the tests run on.
#
#   STIFLYT2_SSH=<user>@<server> tests/browser/run.sh
#
# Starts a viewer there on the test database (port 8101, local, no sign-in), makes the clean
# route candidates of one area yours in it, opens a tunnel, walks through the pages in Chrome on
# this machine (changing a route's name there to try undo and redo), then the field page as on a phone (sending an
# issue and a photo there), and stops the viewer again. With SHOTS=<directory>, pictures of the pages instead. Run it after pytest, not during: pytest makes the test
# database anew. STIFLYT2_DIR is the checkout on the server (stiflytv2), AREA the area (bre).
set -u
: "${STIFLYT2_SSH:?name the server: STIFLYT2_SSH=<user>@<server>}"
dir=${STIFLYT2_DIR:-stiflytv2} area=${AREA:-bre} port=${PORT:-8113}
here=$(cd "$(dirname "$0")" && pwd)
ssh_() { ssh -o BatchMode=yes -o ConnectTimeout=20 -o ServerAliveInterval=15 "$STIFLYT2_SSH" "$@"; }

stop() {
    [ -n "${tunnel:-}" ] && kill "$tunnel" 2>/dev/null
    ssh_ 'bash -s' <<'REMOTE'
for pid in $(pgrep -u "$USER" -f "uvicorn stiflyt2.api.app:app --host 127.0.0.1 --port 8101"); do kill "$pid"; done
REMOTE
}
trap stop EXIT

ssh_ "DIR=$dir AREA=$area bash -s" <<'REMOTE' || exit 2
cd "$DIR" || exit 1
pgrep -u "$USER" -f pytest >/dev/null && { echo "pytest is running: wait for it"; exit 1; }
for pid in $(pgrep -u "$USER" -f "uvicorn stiflyt2.api.app:app --host 127.0.0.1 --port 8101"); do kill "$pid"; done
conn=$(grep '^STIFLYT2_TEST_ROLE_CONN=' .env | cut -d= -f2- | tr -d "\"'")
# No account for the property register: the walk-through asks it about nobody.
# The pages held to the content security policy, whatever the service itself is set to: what it stops is a fault.
export STIFLYT2_API_DSN="dbname=stiflyt2_test user=stiflyt2_api $conn" STIFLYT2_EDITOR="Test Editor" STIFLYT2_GOOGLE_CLIENT_ID="" STIFLYT2_CSP=enforce \
       STIFLYT2_MATRIKKEL_USERNAME="" STIFLYT2_MATRIKKEL_PASSWORD=""
# The features that are given to nobody of themselves are switched on for all, in the test database, to be tried.
.venv/bin/python -c "
import psycopg
with psycopg.connect(dbname='stiflyt2_test', autocommit=True) as c:
    c.execute('SET ROLE stiflyt2_owner')
    for key in ('trips', 'presence', 'issues', 'photos', 'reports', 'landowners', 'planner', 'tracks', 'field', 'authorities', 'admin', 'unnumbered', 'networks', 'network-signs'):
        c.execute(\"INSERT INTO access.feature (key, state, by) VALUES (%s, 'all', 'the walk-through') ON CONFLICT (key) DO UPDATE SET state = 'all'\", (key,))
    # A trail of DNT's with no route number, beside the area's routes: one of their segments, moved 300 m.
    c.execute('RESET ROLE')
    c.execute(\"SET ROLE stiflyt2_import\")
    c.execute(\"DELETE FROM source_index.unnumbered_segment WHERE segment_id = 'walk-lone'\")
    c.execute(\"DELETE FROM source_index.trail_segment WHERE id = 'walk-lone'\")
    c.execute(\"\"\"INSERT INTO source_index.trail_segment (id, version_id, geom, length_m, marked, updated, route_ids, codes, maintainers, attrs)
        SELECT 'walk-lone', version_id, ST_Translate(geom, 0, 300), length_m, true, updated, '{}', '{f_19920701}', '{\\\"DNT | DNT Drammen og Omegn\\\"}', attrs
        FROM source_index.trail_segment WHERE codes = '{bre18}' ORDER BY length_m DESC LIMIT 1\"\"\")
    c.execute(\"INSERT INTO source_index.unnumbered_segment VALUES ('walk-lone', %s, 'DNT Drammen og Omegn', 'DNT Drammen og Omegn', 'The lone way')\", ('$AREA',))
    # Two huts of UT.no's: DNT's, beside the area's routes, and a private one.
    c.execute('RESET ROLE')
    c.execute('SET ROLE stiflyt2_owner')
    c.execute(\"\"\"INSERT INTO ops.utno_hut (number, geom, kind, whose, name, page, read_at)
        SELECT v.n, ST_Translate(ST_StartPoint(ST_GeometryN(t.geom, 1)), v.dx, 1500), v.kind, v.whose, v.name, '{}', now()
        FROM source_index.trail_segment t, (VALUES (900001, 0, 'unstaffed', 'dnt', 'The walk hut'), (900002, 1500, 'staffed', 'private', 'The other house')) v(n, dx, kind, whose, name)
        WHERE t.id = 'walk-lone' ON CONFLICT DO NOTHING\"\"\")
    # A trail network: whatever of DNT's lies within 6 km of it.
    c.execute(\"\"\"INSERT INTO ops.trail_network (name, association, geom, said_by)
        SELECT 'The walk wood', 'DNT Drammen og Omegn', ST_Envelope(ST_Buffer(ST_StartPoint(ST_GeometryN(geom, 1)), 6000)), 'the walk-through'
        FROM source_index.trail_segment WHERE id = 'walk-lone' ON CONFLICT DO NOTHING\"\"\")
    # And a sign that hangs there, to be renewed.
    c.execute(\"\"\"INSERT INTO ops.hung_sign (number, spot, area, status, arrow, checked, lines, geom)
        SELECT 'walk-1', 'The walk post', 'The walk wood', 'Må fornyes', 'Venstre', '2024-05-05', '[{\\\"text\\\": \\\"The walk hut\\\", \\\"km\\\": 1.5}]', ST_StartPoint(ST_GeometryN(geom, 1))
        FROM source_index.trail_segment WHERE id = 'walk-lone' ON CONFLICT DO NOTHING\"\"\")
"
nohup .venv/bin/uvicorn stiflyt2.api.app:app --host 127.0.0.1 --port 8101 --app-dir src > /tmp/stiflyt2-test-viewer.log 2>&1 &
for _ in $(seq 20); do curl -s -o /dev/null http://127.0.0.1:8101/api/v1/status && break; sleep 0.5; done
curl -s -X POST "http://127.0.0.1:8101/api/v1/areas/$AREA/routes"; echo
# A route that is discontinued and kept, for the walk to find: laid out between the ends of one of the area's routes,
# by another than the page's editor, whose undo it is then no part of.
PYTHONPATH=src .venv/bin/python - <<'PY'
import os

import psycopg

from stiflyt2.config import settings
from stiflyt2.domain import routes

area = os.environ["AREA"]
with psycopg.connect(settings.api_dsn) as c:
    if not c.execute("SELECT 1 FROM core.route WHERE status = 'active' AND code = %s", (f"{area}97",)).fetchone():
        for (rid,) in c.execute("""SELECT id::text FROM core.route WHERE status = 'active' AND season = 'summer' AND lower(code) LIKE %s
                                   ORDER BY length(code), code""", (f"{area}%",)).fetchall():
            ends = [(e["lon"], e["lat"]) for e in routes.detail(c, rid)["ends"]]
            if len(ends) != 2:
                continue
            old = routes.lay_out(c, "Walk Setup", ends, f"{area}97", "The old way round")
            routes.discontinue(c, old, routes.detail(c, old)["version"], "Walk Setup", "given up for the reindeer", "2009-01-01")
            print(f"{area}97 laid out and discontinued")
            break
PY
REMOTE

ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=15 -L "$port:127.0.0.1:8101" "$STIFLYT2_SSH" &
tunnel=$!
sleep 2
# Pictures of the pages instead of the walk (SHOTS=<directory>): to see how they look. Changes nothing.
if [ -n "${SHOTS:-}" ]; then node "$here/shots.mjs" "http://localhost:$port/" "$SHOTS" "$area"; exit $?; fi
STIFLYT2_EDIT=1 node "$here/smoke.mjs" "http://localhost:$port/"
walked=$?
# The field page, as on a phone: it sends an issue and a photo, so only here, on the test database.
FIELD_SHOT="${FIELD_SHOT:-}" node "$here/field.mjs" "http://localhost:$port/" "$area" || walked=1
exit $walked
