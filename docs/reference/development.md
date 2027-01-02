# Development and setup

Running the tool, its tests and its data on a server of your own. Part of the reference to Stiflyt v2; the overview is the [README](../../README.md).

## Development

Development and tests run on a server (checkout in `~/stiflytv2`) against
its PostgreSQL 16, PostGIS 3.4 and GDAL 3.8.

```bash
.venv/bin/pytest                      # uses the throwaway database stiflyt2_test
.venv/bin/stiflyt2 sources list       # what is loaded, and when it was last checked
.venv/bin/stiflyt2 import turrutebasen
.venv/bin/stiflyt2 import stedsnavn
.venv/bin/stiflyt2 import kulturminner
.venv/bin/stiflyt2 import teig 4644   # one municipality
.venv/bin/stiflyt2 import vegnett 3435   # roads of one municipality
.venv/bin/stiflyt2 import osm jot 105000,6795000,180000,6870000   # OpenStreetMap, to look at
.venv/bin/stiflyt2 import fkb-wfs bre 60000,6820000,130000,6880000
.venv/bin/stiflyt2 refresh            # check everything loaded, import what changed
.venv/bin/stiflyt2 sources verify     # kept original files against their checksums
.venv/bin/stiflyt2 index status       # is the search and map index current
.venv/bin/stiflyt2 placenames search arentzbu
.venv/bin/stiflyt2 routes search bre1
```

**On GitHub** the same tests run on every push to `main` and every pull
request (`.github/workflows/tests.yml`): ruff, then the whole suite, on Ubuntu
24.04 with PostgreSQL 16, PostGIS, pgRouting and GDAL from Ubuntu, Python 3.12
and the libraries in `requirements.lock`, as on the server. It needs no
secrets, and fetches nothing but the packages. The walk through the pages in a
browser (`tests/browser`) is not among them: it runs against the server.

**The pages** are plain files under `src/stiflyt2/api/static`, with no build
step; the service reads them from disk at each request; a page names each
script and style it loads by what is in it, and the browser keeps them till
they change (`api/pages.py`). Scripts are loaded one after the other and share their
names:

| File | What it is |
|---|---|
| `drift.html`, `front.css` | the front page: its markup and its styles |
| `front/page.js` | where one is in the front page, what has been fetched, what the side shows |
| `front/map.js` | its map, and what a click on it means |
| `front/routes.js` | the areas, an area, a route |
| `front/signs.js` | the signs: sites, posts, the order and its basket |
| `front/start.js` | what happens when it opens |
| `index.html`, `editor/editor.css` | the route editor: its markup and its styles |
| `editor/map.js` … `editor/open.js` | its parts, each saying at its top what it holds |
| `editor/start.js` | what happens when it opens: last, so that what the server answers finds every part there |
| `common.js` | for both: elements from data, asking the server, moving the map, the language |
| `lang/nb.js` | the texts of the pages in Norwegian, by the English they are of |
| `maplayers.js` | for both: the layers they share (sign posts, issues, photos, tracks, heritage sites, DNT's trails without a number) and their buttons |
| `basemap.js`, `profile.js`, `profile.css` | for both: the base maps, and a route's height profile |

A further part of operations gets a file of its own under `front/`.

**The language of the pages.** English is the text in the code, and Norwegian
(bokmål) is looked up by it in one table, `lang/nb.js`
([glossary](norwegian-glossary.md)). A text that a person reads is marked
where it stands, and what the table lacks is shown in English, so a page can
come into Norwegian part by part: the front page and the route editor have,
and what the server says is on its way (below). The ways of marking, all in
`common.js`:

| In the code | In the table | For |
|---|---|---|
| `tx("Cancel")`, ``tx`${n} of ${m} done` `` | `"Cancel"`, `"{0} of {1} done"` | a text of the page; what is put in is kept apart from the words |
| `many(n, "photo", "photos")` | `"photo|photos": "bilde|bilder"` | a number of things, with the noun in the right form |
| `txOf(word)` | the word itself | a word that came from the server (a kind, a phrase from a list of its own) |
| `txAs("Done", "a route")` | `"Done [a route]": "Ferdig"` | a word that is two in Norwegian: which one is meant (beside `"Done": "Gjort"`, an issue dealt with) |

A sentence is marked whole, with places for its values, and not put together
from pieces that only make sense in English. Numbers and days are written
with `NUMBERS` and `DATES` (`n.toLocaleString(NUMBERS)`). What a person has
written (a route's name, an issue, what a sign says) is not translated.
`tests/test_lang.py` reads the scripts (and the one the route editor has in its
page) and fails when a marked text is not in
the table, or the table has one that is used nowhere; the walk below chooses
Norwegian in the band and fails when the pages asked for a text the table
lacks (`untranslated`). The choice is the browser's language to begin with
and is kept in the browser (`stiflyt2.lang`).

A whole script is marked with `tools/lang/mark.mjs`, which reads it by its
syntax and leaves alone what is not for a person (how to run it is at its
top); `tools/lang/keys.mjs` lists what is then to be translated. The route
editor's script is in its page: it was cut out into a file for the two, and
put back. The marking misses a template of one small word and a value
(`${n} pieces`), and takes an address or a class that reads like words for a
text: both lists it prints are gone through by hand, and the page is looked at
in Norwegian afterwards, since a text that was never marked is in no list.

**What the server says** in whole sentences (what a change was, a finding, a
correction for Kartverket, a refusal) it says in the language of the one who
asked, the same way (`stiflyt2/say.py`): English is the text in the code, and
`src/stiflyt2/lang/nb.json` has what each is in Norwegian.

| In the code | In the table | For |
|---|---|---|
| `tx("no such place")`, `tx("{0} stops {1} short of {2}", a, d, b)` | the text itself, `{0}` where a value goes | what is said while a request is answered |
| `later("a stretch divided")` … `tx(_WHAT[kind])` | the text itself | a text set where a module is read (a list of phrases): marked there, said by `tx` where it is used |
| `many(n, "stretch", "stretches")` | `"stretch|stretches": "strekning|strekninger"` | a number of things |
| `listed(names)`, `num(18.8, 1)`, `day(date)` | | a, b and c; a decimal number; a day, as the language writes them |

The pages name their language with every request (the header
`X-Stiflyt-Lang`, sent with `THROUGH`); a file or a page fetched by a link
names it in its address (`lang=nb`: the corrections for Kartverket, the sheet
of landowners, the route card); and the pages leave it with the browser (the
cookie `stiflyt2_lang`) for what the browser is sent to without them: the
guide, which is a page for each language (`guide.html`, `guide.nb.html`), and
the pages for signing an assistant in. An assistant and a script name none and
are answered in English, and what is kept in the database (what was taken back, the title
of an item of work) is kept in English whoever asked. A sentence is one whole
text here too: "{0} runs there" and "{0} run there" are two, not one with a
piece put in. `tests/test_say.py` reads the code and fails when a marked text
is not in the table or the table has one that is used nowhere.
`tools/lang/mark.py` marks a module (what a refusal is raised with by itself,
the rest named by line) and `tools/lang/keys.py` lists what is then to be
translated; both read the code as Python 3.12 has it, so they are run on the
server.

**A walk through both pages in a real browser**, with real clicks, is
`tests/browser/smoke.mjs` (Node 22 and Chrome on your own machine, nothing to
install). It changes nothing: every request but GET is stopped before it
leaves the browser. `tests/browser/run.sh` starts a viewer on the test
database on the server, opens a tunnel and runs it:

```bash
STIFLYT2_SSH=<user>@<server> tests/browser/run.sh
STIFLYT2_TOKEN=… node tests/browser/smoke.mjs http://localhost:8100/     # a service with sign-in, read-only
```

A change to a page is live as soon as its file is in the checkout the
service runs from. So a change is tried in a second checkout first
(`STIFLYT2_DIR=stiflytv2-try`, with `.venv` linked and `.env` copied from the
first, and `PYTHONPATH=src` for pytest), and copied to the first when the
tests and the walk-through pass.

A source, municipality or box is added by importing it once. After that
`refresh` keeps it current: it asks the source for the file's date and size
and downloads only when they differ from the active snapshot. A delivery that
fails to load, loses more than 20 % of a layer (a box of `fkb_wfs`: and more than 25 paths) or changes more than half of
one is refused and changes nothing; `refresh` then exits with status 1. The path service (`fkb_wfs`) is asked
three times, some seconds apart, before a box of it is given up for the night.

`refresh` ends by bringing `source_index` up to date. That index is what
search and, later, the API and map read. It is derived data: `stiflyt2 index
build --force` rebuilds all of it from the stored snapshots.

On the server `deploy/refresh-nightly.sh` runs `refresh` from cron at 07:00
UTC, after Kartverket has made the day's Turrutebasen file. An OpenStreetMap box checked within the last seven days is left alone
unless `refresh osm` asks for it by name. `refresh` also removes the original files of all but the newest 14
snapshots per source and scope (`STIFLYT2_KEEP_ARTIFACTS`; 0 keeps all; 3 on the server). The
database keeps every snapshot in full.

## Starting over

Everything that is yours (places, routes, stretches, the history, undo) is
the schemas `core` and `history`: the overlay. The imported sources are not
part of it.

```sh
.venv/bin/stiflyt2 overlay backup                         # a copy in var/backup/, and one of the tool beside it
.venv/bin/stiflyt2 overlay reset --database stiflyt2      # remove all of it; a copy is written first
.venv/bin/stiflyt2 overlay restore var/backup/overlay-….dump --database stiflyt2
.venv/bin/stiflyt2 overlay restore var/backup/tool-….dump --database stiflyt2
```

`reset` leaves the overlay as on a new installation: afterwards
`stiflyt2 places make --area jot` and `stiflyt2 routes make jot` make an
area's places and routes again. `restore` puts a copy back exactly, ids and
history included, and writes a copy of what it replaces. Both ask before
they go on, and only when the database is named. Restart the viewer after.

Beside the overlay is kept what is about the tool and the work done with it:
who may use it (`access`), the feedback, and operations (`ops`: signs,
issues, reports, photos as records, and their undo). `backup` writes a copy
of it too (`tool-….dump`), and `restore` knows it by what it holds. It is put
back row for row into the tables as they are, in one transaction: where the
copy does not fit them (from before a migration that changed a table),
nothing is changed; a table the copy has nothing of is left empty and named.
Put back both copies of the same night: operations hang on the routes by
their ids. The photo files themselves are in neither copy: their copy off the
server is the bucket, below.

## A bucket for the files people add

Photos and GPX tracks are files on the server's disk. With a bucket (any
object storage that speaks S3) they are kept there too, the originals of the
photos only there, and the nightly copies of the database beside them
([photos](photos.md), "Where the files are"). Setting it up:

1. With the provider: a bucket that is private, and an access key that
   reaches that bucket and nothing else (where a key is for a whole project,
   a project of its own).
2. In `.env`:

   ```
   STIFLYT2_S3_ENDPOINT="https://<location>.<provider>"
   STIFLYT2_S3_BUCKET="<the bucket's name>"
   STIFLYT2_S3_ACCESS_KEY="…"
   STIFLYT2_S3_SECRET_KEY="…"
   ```

   Also there to set: `STIFLYT2_S3_REGION` (the first word of the endpoint's
   name where left out), `STIFLYT2_S3_ADDRESSING` (`virtual`, the bucket's
   name before the endpoint's, or `path`), `STIFLYT2_S3_PREFIX` (put before
   every name in the bucket), `STIFLYT2_S3_LINK_SECONDS` (300) and
   `STIFLYT2_FILES_CACHE_BYTES` (2 GB).
3. Try it, then restart the service:

   ```sh
   .venv/bin/stiflyt2 files try        # puts a file there, fetches it by a link, sees that the bucket is private
   .venv/bin/stiflyt2 files push       # everything on the disk that the bucket lacks; originals then leave the disk
   .venv/bin/stiflyt2 files check      # every photo and track the database has is in the bucket
   .venv/bin/stiflyt2 files status     # how much is where
   ```

From then on the nightly copy (`deploy/backup-nightly.sh`) runs
`stiflyt2 files nightly`. On a new server, with the database put back and
the same bucket set up, nothing needs fetching: thumbnails and copies to show
come back to the disk as they are asked for.

## Setup

Setting up from nothing, where your OS user is not a PostgreSQL superuser:

1. Once, as a superuser: `ALTER ROLE <you> CREATEROLE`, create the database
   `stiflyt2_template` owned by you, and `CREATE EXTENSION postgis` in it.
2. `createdb -T stiflyt2_template stiflyt2`, then
   `psql -d stiflyt2 -f db/bootstrap.sql`, `.venv/bin/alembic upgrade head`
   and `.venv/bin/alembic -n domain upgrade head`.
3. Give `stiflyt2_import` and `stiflyt2_api` passwords and put them in
   `~/.pgpass` for host `127.0.0.1`.
4. A `.env` in the checkout:

   ```
   STIFLYT2_IMPORT_DSN="host=127.0.0.1 dbname=stiflyt2 user=stiflyt2_import"
   STIFLYT2_API_DSN="host=127.0.0.1 dbname=stiflyt2 user=stiflyt2_api"
   STIFLYT2_EDITOR="Your Name"
   STIFLYT2_TEST_TEMPLATE=stiflyt2_template
   STIFLYT2_TEST_ROLE_CONN="host=127.0.0.1"
   ```

With a superuser OS account and password-free local logins, none of steps 1,
3 and 4 are needed: `createdb stiflyt2` and continue from step 2.
