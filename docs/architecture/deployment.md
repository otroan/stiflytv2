# Parallel deployment beside v1

Proposal. v1 facts come from the service files and scripts in the v1 repos.
Goal: v2 runs beside v1 and cannot disturb it.

## The host, inspected 2026-11-14

- One Linux host, shared with v1 in production.
- PostgreSQL 16.15, one cluster. PostGIS 3.4.2, `pg_trgm` and `pgcrypto` are
  available.
- GDAL 3.8.4 and Python 3.12.3 are installed. Port 8100 was free.
- Local socket logins are tied to the OS user; other roles log in with a
  password over `127.0.0.1`.
- Not checked: the reverse proxy and TLS setup, and when the v1 importer runs.

The same host is the development machine for now. A development database
`stiflyt2` (1.7 GB with three sources loaded), a template `stiflyt2_template`
holding the extensions, and the four `stiflyt2_*` roles exist on the cluster.
The checkout is in the developer's home directory, not yet the
`/opt/stiflyt2` layout below.
No vhost, OS user or service has been added.

The map viewer runs as the developer's user on `127.0.0.1:8100` (`deploy/viewer.sh`),
started at boot from the crontab, and reached through an SSH tunnel. It is not
behind the reverse proxy yet: see the next section.

One scheduled job exists, in that user's crontab since 2026-11-14:
`deploy/refresh-nightly.sh` at 07:00 UTC (04:30 until 2026-11-19: Kartverket
makes the Turrutebasen file between 04:40 and 06:25 UTC, so the earlier run
always fetched the file of the day before). It checks every loaded source and
imports what changed, logging to `var/log/refresh.log` and to
`import_control.check_log`. Original delivery files are kept for the newest
3 snapshots per source and scope on the server (`STIFLYT2_KEEP_ARTIFACTS=3`
since 2026-12-13, to make room for the rest of DNT's areas; 14 before, and
the default); the database keeps every version. Nothing
alerts on a failed night yet: `stiflyt2 sources list` shows the latest check.

## Opening it under its own name, with sign-in (2026-11-16)

**Switched on 2026-11-16**: the public address (here
`https://stiflyt2.example.org/`) answers with a Let's Encrypt certificate, and nothing is given to anyone not signed in,
straight on the host included. What follows is how it was done, and how to go
back. The proxy on the host is Caddy,
which serves v1 under its own name and fetches
its Let's Encrypt certificates by itself. Sign-in is Google, as in v1
(Authlib and a signed session cookie), with a client of v2's own.

Before the steps below were done the service ran **local**: it answers only
requests made straight to `127.0.0.1:8100` (an SSH tunnel), as the one editor
named in `STIFLYT2_EDITOR`, and refuses anything a proxy has passed on. So
adding the Caddy block before the sign-in settings shows a refusal to the
world, not the map.

What only the person who runs the server can do, in this order:

1. **A Google OAuth client.** In Google Cloud Console, Credentials, "OAuth
   client ID", type Web application. Authorised redirect URI:
   `https://stiflyt2.example.org/api/v1/auth/callback`. (A client of its own,
   not v1's: v1's redirect URIs and secret are left alone.)
2. **The settings**, in `~/stiflytv2/.env` on the server (not in the
   repository):

   ```
   STIFLYT2_GOOGLE_CLIENT_ID="….apps.googleusercontent.com"
   STIFLYT2_GOOGLE_CLIENT_SECRET="…"
   STIFLYT2_SESSION_SECRET="…"        # .venv/bin/python -c "import secrets; print(secrets.token_urlsafe(48))"
   STIFLYT2_PUBLIC_URL="https://stiflyt2.example.org"
   ```

3. **Who may sign in**, before anyone tries:

   ```sh
   .venv/bin/stiflyt2 access add ola@… "Ola Nordmann" --role editor
   .venv/bin/stiflyt2 access add kari@… "Kari Nordmann" --role editor     # or reader
   .venv/bin/stiflyt2 access list
   ```

   The name is what changes are recorded under. For whoever was the editor
   named in `STIFLYT2_EDITOR`, use that name exactly, so that what was done
   before sign-in is still theirs, Undo included.
4. **Restart the viewer**: `deploy/viewer.sh restart`. From now on nobody
   gets anything without signing in, over the tunnel too.
5. **The proxy**, as root. Add to Caddy's configuration, beside v1's block
   and without touching it, then `sudo systemctl reload caddy`:

   ```
   # --------------------
   # Stiflyt v2
   # --------------------
   stiflyt2.example.org {
       reverse_proxy 127.0.0.1:8100
   }
   ```

   Caddy gets the certificate at the first request (the name already points
   here). Then open the public address.

To go back: remove the Caddy block and reload; remove the four settings and
restart, and the service is local again.

A token for an assistant or a script, acting as a listed person:
`.venv/bin/stiflyt2 access token ola@… "Claude Code" --through mcp`. It is
shown once. The program sends it as `Authorization: Bearer …`.

## Keeping it running, and knowing when it does not (2026-12-20)

**systemd** keeps the service and the practice copy running: `stiflyt2-viewer` and `stiflyt2-practice` (started
again 5 s after they fall over, and at boot) and `stiflyt2-watch.timer` (every minute, `deploy/viewer.sh watch`: one
that runs and does not answer is started again; the heartbeat "viewer"). Installed once by the server's owner:

    sudo deploy/systemd/install.sh

which also lets the service's user start the two again without a password (`/etc/sudoers.d/stiflyt2`), so
`deploy/viewer.sh restart` and `deploy/practice.sh restart` go on working (through systemd), and takes the start at
boot out of the crontab. Until it is installed, the two are started as before (`@reboot`, by hand).

What the crontab of the service's user has, all from the checkout:

    20 */3 * * * .venv/bin/stiflyt2 files copy-now >> var/log/backup.log 2>&1   # what is yours, every 3 hours
    50 3 * * *  deploy/backup-nightly.sh         # the nightly copies; heartbeat "nightly-copy"
    0 7 * * *   deploy/refresh-nightly.sh        # the sources, heights, trail base; heartbeat "refresh"

- **Alive:** `GET /api/v1/alive` answers anybody, signed in or not, `{"alive": true}` when the service and its
  database answer (503 when the database does not). For a check from outside (UptimeRobot and the like).
- **The watch** (`deploy/viewer.sh watch`, every minute) starts the service again where it runs and does not answer
  at all, and says so in `var/log/watch.log` and with the feedback. systemd does not tell anybody anything: what
  tells is the heartbeats and the check from outside.
- **Heartbeats:** with `STIFLYT2_HEARTBEAT_URL` set (healthchecks.io: `https://hc-ping.com/<ping key>`), each job
  sends `<address>/<job>` when it has run, and `/fail` after it when it failed: `viewer` every minute,
  `nightly-copy`, `refresh`. The service outside tells somebody when they stop coming, or say failed: also when
  the whole server is gone, which nothing on it can tell.
- **Alerts:** what the page warns of (`stiflyt2 health`) is sent after the nightly copy, by e-mail
  (`STIFLYT2_SMTP_*`, `STIFLYT2_ALERT_TO`) and to a push address (`STIFLYT2_ALERT_URL`), where they are set.
  It warns also when the disk is more than 85 % full.
- **Copies:** the nightly copies (newest 14 on the disk and in the bucket, `backups/`), compressed since
  2026-12-20, and a copy of what is yours every three hours (newest 2 on the disk, 8 in the bucket,
  `backups/day/`). The copy to a git repository stopped on 2026-12-12 (over 100 MB a file).
- **Putting them back:** `deploy/restore-drill.sh` fetches the newest copies from the bucket, puts them back on a
  database of its own made from nothing, compares what they hold with the real one, and takes it away again
  (`var/log/drill.log`). Every quarter, and after a large change to the tables.
- **Logs:** `var/log/viewer.log` (what the service says, with times) and `viewer-access.log`, each kept to
  20 MB a file (`deploy/logging.json`); a crash before logging is set up goes to `viewer.out`.
- **What it is built from:** `requirements.lock` has the versions running; MapLibre, the pages' fonts (Barlow) and
  the map's labels (Open Sans glyphs) are served from `static/vendor/`, not from a CDN, Google Fonts or a demo server.
- **What the browser keeps:** a page names each script and style of the tool's own with a mark of what is in it
  (`/static/common.js?v=…`, `api/pages.py`), and what is asked for under such an address, or under `static/vendor/`,
  the browser keeps for good. The page itself is asked about every time and answered "unchanged" (304) when it is.
- **Answers kept:** the heavy answers (the list of areas, an area's report, its signs, proposals, odd things,
  corrections) are kept in the service's memory until the data they are made from changes (`api/kept.py`); a
  restart starts them anew.

Left for the server's owner (root, or an account outside the tool): installing the systemd units (above); a check
from outside of `/api/v1/alive`, and the heartbeats' service (`STIFLYT2_HEARTBEAT_URL`); a limit on a request's size in Caddy (`request_body {
max_size 50MB }`; the service compresses its answers itself); versioning or an object lock on the bucket, so that the server's own key cannot delete the copies; archiving
of the database's write-ahead log, so that minutes, not hours, can be lost; the reboot the server waits for.

## Sign-in for an assistant (2026-12-01)

Where people sign in at a public address, an assistant's client can be given
the address alone ([ADR-007](ADR-007-sign-in-for-assistants.md);
[reference](../reference/assistant.md), "Connecting Claude"). Nothing new is
set up for it: no client at Google, no line in the proxy (it passes
`/.well-known/…` and `/oauth/…` on like everything else), no secret. What
there is to say:

- Which clients are let ask, by the host of their own description of
  themselves: `STIFLYT2_OAUTH_CLIENT_HOSTS` (several with commas between;
  `claude.ai` unless said otherwise). `STIFLYT2_OAUTH_ACCESS_SECONDS` (3600)
  and `STIFLYT2_OAUTH_REFRESH_DAYS` (90) are how long a connection's token
  holds, and how long a connection that is not used stays one.
- Who may: `stiflyt2 access feature assistant all`, or
  `stiflyt2 access give kari@… assistant` for one person. Until one of them
  is said, nobody may.
- The tables are made by the import track's migration `0031`
  (`.venv/bin/alembic -n alembic upgrade head`); a practice copy is made anew
  after it.

From anywhere outside, these tell whether a client will find its way:

```sh
curl -si -X POST https://stiflyt2.example.org/mcp | grep -i -E '^HTTP|^www-authenticate'   # 401, resource_metadata="…"
curl -s https://stiflyt2.example.org/.well-known/oauth-protected-resource/mcp          # "resource" is the address a person types
curl -s https://stiflyt2.example.org/.well-known/oauth-authorization-server            # "issuer" is the address without /mcp
```

The address must answer under the one name people type: a redirect from
another name loses the token on the way. A client's servers remember what the
two descriptions say for some minutes.

## A practice copy (2026-11-30)

For people to get used to the tool without touching the real routes:
`deploy/practice.sh make` makes a database of its own (`stiflyt2_practice`)
from the real one as it is at that moment, and starts a service of its own on
`127.0.0.1:8110` from the same checkout, with the settings in
`var/practice/env` laid over `.env`. Making it anew takes back everything
done in it, and is what to do after a migration of the real database.

**People do not go to it.** It has no address, proxy block or sign-in of its
own, and listens on the server only. Those who have the feature `practice`
in the real one (`stiflyt2 access give <email> practice`) are offered
"Practise in a copy" at the foot of the pages they know, and one who only
looks there also in a line under the band at the top. Chosen, it holds
for that tab: everything the page asks goes to `/practice/api/v1/…`, which
the real service sends on to the copy, saying who is asking
(`stiflyt2/practice.py`, `api/practice.py`). The band is dark green in place
of red, a line under it says "Practice copy", from when, and "Back to the
real routes". An assistant practises at `<the real address>/practice/mcp`
with the token it has, and is told at once that it is a practice copy.

The copy takes the real service's word for who is asking, and for nothing
else: what that person may do there is the copy's own list, so an observer
in the real one can be an editor in the copy (`var/practice/editors`: e-mail
addresses, one a line; everybody else is in it as in the real one). The word
the two share is in `var/practice/key`, made when the copy is first started
and readable by the service's user only; the real service reads it from
there, so a copy that is there is offered without a restart of the real one.
`deploy/practice.sh cli access …` is the command line on the copy.

In it: the routes, places, signs, issues, reports and people as in the real
one, and Turrutebasen, the mapped paths and roads, the place names and
OpenStreetMap as indexed there. Left out, as too large to keep twice on this
disk: the heritage sites, the property map and the walk network, so the
planner, the trips and who owns the ground are switched off in it. Nothing
of the real one's reaches out from it: no property register, no alerts, no
bucket, no nightly jobs. The photos are the real ones' files, linked and not
copied; a photo added in practice is kept apart.

It does not start by itself after a reboot unless the crontab says so
(`@reboot … deploy/practice.sh start`). While it is away, one who is
practising is put back among the real routes and told why.

## Layout

v1 keeps its own database, database roles, OS user, directories, service,
hostname, deploy timer and backup. None of them is shared with v2:

| Piece | v2 |
|---|---|
| Database | new database `stiflyt2`, same PostgreSQL cluster |
| DB roles | `stiflyt2_owner`, `stiflyt2_migrate`, `stiflyt2_import`, `stiflyt2_api`; no rights on v1's database |
| OS user, code | `stiflyt2`, `/opt/stiflyt2` |
| Raw source files | `/var/lib/stiflyt2` |
| Services | `stiflyt2-api.service` on `127.0.0.1:8100`; `stiflyt2-worker.service` |
| Hostname | a name of its own, pointing at the same host, as a separate vhost |
| Deploy | manual `deploy.sh` at first |
| Backup | nightly dump of `core` and `history`, separate files |

## Why

- **Separate database, not new schemas in v1's.** The v1 loader drops and
  recreates schemas by name prefix and manages grants by prefix. A separate database is out of its reach and can be dropped and
  recreated freely. Cost: no joins to v1's teig and stedsnavn; v2 imports its
  own stedsnavn.
- **Separate hostname, not a path.** Own session cookie, own Google OAuth
  redirect URI, no edits to v1's proxy rules.
- **No second PostgreSQL or container on the server.** It would compete with
  v1 for memory. Docker Compose is for laptops.

## Protecting v1 on shared resources

- **PostgreSQL:** `ALTER ROLE ... CONNECTION LIMIT` and `statement_timeout`
  on the v2 login roles. Connecting to v1's database is already revoked
  from PUBLIC; verify it.
- **CPU and memory:** `MemoryMax=` and a low `CPUWeight=` on both v2 units.
- **Schedule:** v2 imports run outside v1's nightly refresh and deploy.
- **Disk:** v2 retains snapshots. Check free space first; index only the
  pilot area; keep a retention setting for old raw artifacts.
- **Server packages:** `pg_trgm` and `postgis` are enabled per database. No
  PostgreSQL or PostGIS upgrade for v2's sake. The route engine runs
  in-process, so no pgRouting package is needed.
- **Python:** own interpreter (3.12+) and venv under `/opt/stiflyt2`; the
  system Python is left alone.
- **Secrets:** own `.env`, own session secret, own OAuth client.

## Check on the host before installing

1. PostgreSQL and PostGIS versions; whether `pg_trgm` is available.
2. Free disk and RAM; current size of v1's database.
3. Which reverse proxy fronts v1 and how TLS certificates are issued.
4. When the v1 importer's cron job runs.
5. Whether Python 3.12+ is installed or needs adding.
6. That port 8100 is free.

## Install steps (each reversible)

1. Vhost and TLS certificate for the new name, proxying to
   `127.0.0.1:8100`. The DNS record exists. Until the vhost is added, the name
   reaches whatever the proxy serves by default, which may be v1.
2. Create OS user `stiflyt2`, `/opt/stiflyt2`, `/var/lib/stiflyt2`.
3. Run `bootstrap.sql` as superuser: database, roles, schemas, extensions.
4. Clone, create venv, install the versions in `requirements.lock` (`pip install -r requirements.lock`, then
   `pip install --no-deps -e .`), run both Alembic tracks as `stiflyt2_migrate`.
5. Install and start the two systemd units.
6. Add the v2 backup timer.

## Removal

Stop and disable the two units, drop database `stiflyt2` and its roles, remove
the vhost, `/opt/stiflyt2` and `/var/lib/stiflyt2`. Nothing of v1 is touched.
