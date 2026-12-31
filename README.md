# Stiflyt v2

**DNT's own map of its hiking routes, and the tool to keep it.**

The Norwegian Trekking Association (DNT) and its member associations mark,
sign and look after thousands of kilometres of routes in Norway's mountains.
Stiflyt is where those routes are kept as DNT knows them: corrected,
connected into one network, and with everything that is done to them (signs,
inspections, work parties, what is wrong out there, photos and tracks)
hanging on the routes themselves.

![An area on the front page: its routes on Kartverket's map, and what can be said about them in numbers](docs/images/front.jpg)

## The problems it solves

- **The map is Kartverket's, and the corrections are DNT's.** Norway's
  hiking routes are in Kartverket's Turrutebasen, and it has errors: a route
  laid along a path that was moved years ago, a number on the wrong segment,
  a route that stops short of the hut, two numbers for one route. Only
  Kartverket edits it, and there was no record of what DNT says is right.
  Stiflyt keeps DNT's corrected copy, laid on Turrutebasen and on the mapped
  paths (FKB) and roads (NVDB), and works out what Kartverket is to be told,
  segment by segment, by Turrutebasen's own ids.
- **A route is more than a line.** Signs, distances, walking times,
  descriptions and trip plans all depend on how the routes connect: which
  route ends at which hut, which stretch several routes share. Stiflyt keeps
  the routes as a network of stretches between junctions, with the huts and
  their arrival points, and keeps watch over it: every route one line, every
  end at a named place.
- **Signs were worked out by hand.** What each sign says (where to, how far,
  which way) follows from the routes. Stiflyt works it out from them, keeps
  what a person decides on top, and keeps both right when a route is mended.
- **Upkeep lived in spreadsheets and memory.** When was a route last
  inspected, when did it last have a work party, what is wrong on it now,
  what are walkers to be told? Stiflyt keeps it with the route, on the map.
- **Winter routes are staked anew every winter**, over frozen lakes and bogs,
  and must never be mixed up with the summer's paths. Stiflyt keeps them as
  routes of their own, beside the summer route of their number.
- **Many people work on the same routes.** Area contacts, route
  responsibles, operations staff and volunteers: Stiflyt shows who is at work
  where, keeps each person's changes as an item of work to save or discard,
  and can take any change back.

## What it does

### The routes: the route editor

![The route editor: a route open, its stretches on the map, its descriptions both ways](docs/images/editor.jpg)

- **Make Turrutebasen's routes ours**, one at a time or a whole area at once;
  routes in pieces, with spurs or doubled back are found and left for a
  person.
- **Lay out a new route between points**, along our stretches, Turrutebasen
  and the mapped paths and roads, shown before it is kept. Drag an end, send
  a route another way, close a round trip, carry it on where no stretch leads.
  Where nothing is mapped (a glacier, bare ground) the line is a sketch and
  says so.
- **Fix the line itself** where it is wrong: lay it on the mapped path, bend
  it, divide it; say what each stretch is (path, tractor road, road, glacier,
  water, no path), whether it is marked and signed, and who maintains it.
- **Places**: huts and parking places with their arrival points, so that
  every route ends where people actually arrive.
- **Height**: metres up and down and the profile from Kartverket's height
  model, walking time each way by Naismith's rule, and a grading proposed
  from length and climb.
- **Checks** that find what a map only shows to a patient eye: routes that
  are not one line, ends at no place, one line under two numbers, a number
  that looks misspelt, ice not said to be ice; simple repairs proposed, to
  approve at a glance; a route compared with the mapped paths beside it.
- **Descriptions**: a route as it is walked, in facts, to write from; what
  UT.no says about it now.
- **Discontinued and not published**: a route given up in the terrain, or
  kept and not shown, with since when and why.
- **Handing on**: the corrections for Kartverket as a list and as GeoJSON;
  the routes as they are now, for UT.no and others.

[More: the route editor](docs/reference/route-editor.md),
[what a route is like](docs/reference/route-facts.md),
[handing the routes on](docs/reference/handing-on.md),
[discontinued, not published, withdrawn, manual](docs/reference/route-states.md).

### For everybody: the front page

![A route on the front page: its length, climb, walking time, grading, profile and description](docs/images/route.jpg)

- **Areas and routes**: every area with its routes, kilometres, grading and
  places; each route with its profile, walking times, grading and
  description; a **route card** to print.
- **Lenses** on the routes: the overview, issues, reports, photos, tracks and
  owners, each there for those who have it.
- **Search** for a route by its code, its name or a place it passes, an area,
  or any place in Norway.
- **In English or Norwegian**, chosen in the band at the top: the pages, what
  the service answers and refuses with, the route card and the guide.

[More: the front page](docs/reference/front-page.md),
[the route card](docs/reference/route-card.md).

### Signs

![A sign site: the signs on its post, worked out from the routes](docs/images/signs.jpg)

- Every sign site, post and sign **worked out from the routes**: a sign
  points to the next hut or parking place on its route, or to where the
  route ends, with the distance and the arrow as someone standing at the post
  reads it.
- What a person decides (another text, a further post, no signs here) is
  **laid over and kept**, and follows the sign when the routes are mended;
  what no longer finds its sign is set aside for a person to settle.
- Signs to be made are **chosen into an order**, and an order keeps what each
  sign said. A field sheet per site, for the one who goes there.

[More: signs](docs/reference/signs.md).

### Upkeep

- **Issues and notices**: what is wrong or to be done on a route (a tree
  down, worn marking, a sign to replace), marked on the map, and notices to
  walkers (closed for works, a bridge not out yet) from a date to a date.
- **Reports**: inspections, work parties and diary notes, on whole routes or
  parts of them; when each route was last done, and which are due (an
  inspection every 3 years, a work party every 10).
- **Photos** from the routes, where they were taken.
- **GPX tracks** as phones and watches logged them: cleaned of jumps, stops
  and rides, a stretch laid on a track, and checked against the height model
  and Naismith's rule. Of everything a person has at Garmin Connect, the
  tracks that follow a route are fetched and kept, and nothing else.
- **Who owns the ground** a route crosses, from the property register: for
  those given it by name only.
- **Who manages the land** a route crosses, from public registers: the
  municipalities and counties, protected areas and who manages each, reindeer
  herding and wild reindeer areas, along a route or a part of it, at a hut, and
  for an area's routes.

[More: issues](docs/reference/issues.md), [reports](docs/reference/reports.md),
[photos](docs/reference/photos.md), [tracks](docs/reference/tracks.md),
[who owns the ground](docs/reference/landowners.md),
[who manages the land](docs/reference/authorities.md).

### Planning

- **A walk** from anywhere in Norway to anywhere, on foot, along DNT's routes
  as much as you like, with its climb and time.
- **A trip for work**: say which routes are to be inspected or marked, and
  get a trip on foot that walks every stretch of them with as little as
  possible walked twice, cut into days that end at huts.

[More: planning](docs/reference/planning.md).

### Winter routes

![Jotunheimen in the winter: DNT's winter routes in blue, routes of their own](docs/images/winter.jpg)

- DNT's winter routes are **routes of their own**, with the summer route's
  number and a v (jot11v goes with jot11), over stretches no summer route
  shares; the database refuses a mix.
- A **sun and a snowflake** at the top of both pages switch between the
  seasons; each winter route shows its summer route, and the other way round.
- Made from Turrutebasen's ski trails, a winter route is **carried on to the
  hut** its line stops short of; what Kartverket is to be told of the winter
  routes is told against its ski trails.

[More: seasons](docs/reference/seasons.md).

### Working together

- **Sign-in with Google**, and **roles that are bundles of features**: a
  reader looks, an observer sees everything but who owns the ground, an
  editor changes routes, operations changes signs and upkeep; a feature can
  be given to or taken from one person.
- **Who else is at work now**, and where, at the foot of both pages.
- **An item of work**: what you have changed since you last saved, to save or
  discard as one. **Undo and redo**, your **latest changes**, and **putting a
  route back** to before any change of it.
- **Practising**: a switch in the pages takes one to a copy of
  everything, marked on every page, where nothing done is real; an assistant
  can practise there too.
- **What the tool refuses**, and what people say is missing, is collected
  for whoever looks after the tool.

[More: working together](docs/reference/working-together.md).

### With an assistant

The service speaks the Model Context Protocol, so a person can work on the
routes by talking to an assistant: look a route up, lay it out, mend it, say
what a sign is to say. A change is tried dry first, and what is changed is
recorded under the person's name, as having come through an assistant.

To connect Claude, give it the address of the service with `/mcp` at the end.
It sends you to the service to sign in, and to a page that asks whether it may
work as you; nothing is installed, and there is no token to keep.

- **Claude's desktop app and claude.ai**: Customize, Connectors, "Add custom
  connector", the address, then "Connect".
- **Claude Code**:

  ```
  claude mcp add --transport http stiflyt https://stiflyt.example.org/mcp --scope user
  claude mcp login stiflyt
  ```

[More: connecting Claude](docs/reference/assistant.md#connecting-claude) ·
[what the assistant can do, and looking things up](docs/reference/assistant.md) ·
[why it is built so](docs/architecture/ADR-007-sign-in-for-assistants.md).

## How it is built

- **Sources are taken in as they are, and kept.** Seven sources load as
  immutable snapshots with a difference per delivery: Turrutebasen, place
  names (Stedsnavn) and cultural heritage (Kulturminner) nationwide; property
  parcels (Teig) and roads (NVDB) per municipality; mapped paths (FKB) and
  OpenStreetMap ways per area. They are refreshed every night, and a delivery
  that loses or changes too much is refused. OpenStreetMap is there to look
  at and compare with; its lines are not taken over.
- **What is ours is a layer of its own**: places with their arrival points,
  junctions, stretches with every revision of their line, and routes as
  ordered lists of stretches. Ids hold while things are moved and renamed;
  every change is history, and can be taken back. The database itself holds
  to the rules that matter (a winter route never runs over a summer stretch).
- **The files people add are kept once**, by the digest of what is in them:
  photos and GPX tracks, on the server's disk, or in a bucket (object storage
  that speaks S3) with the disk as a shelf and a cache.
- **What happens to the routes hangs on the routes**: signs, issues and
  reports are kept by what they are about and follow it when the routes are
  mended ([ADR-004](docs/architecture/ADR-004-how-operations-hangs-on-the-routes.md)).
- **One service**: Python and FastAPI on PostgreSQL with PostGIS; two pages
  in plain JavaScript with MapLibre on Kartverket's maps, with no build step;
  the API for both and for an assistant. Every new part is a feature behind a
  flag, and a role is a bundle of features
  ([ADR-005](docs/architecture/ADR-005-features-roles-and-flags.md)).
- **Tested** against a throwaway database, and walked through in a real
  browser, with real clicks, on both pages before anything is put live.

## Where it stands

In use since November 2026 by DNT Oslo og omegn. On 29 November 2026 it held
337 summer routes in use in eight areas (3,421 km of ground), 47 winter routes
in two areas, and 192 huts and other places.

Built: everything above, and signs for the winter routes. Next: a map of the
staked winter routes. What is wanted and not built is in the [to-do list](docs/TODO.md).

## Running it

It runs on a Linux server with PostgreSQL 16, PostGIS 3.4, GDAL 3.8 and
Python 3.12:

```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
createdb stiflyt2 && psql -d stiflyt2 -f db/bootstrap.sql
.venv/bin/alembic upgrade head && .venv/bin/alembic -n domain upgrade head
.venv/bin/stiflyt2 import turrutebasen          # and the other sources
.venv/bin/stiflyt2 import area jot              # the paths and roads of an area
deploy/viewer.sh start                          # the service, on 127.0.0.1:8100
.venv/bin/pytest                                # the tests, on a throwaway database
```

Setting up without a superuser, the nightly refresh, backups and putting the
owned data back: [development and setup](docs/reference/development.md).

## Documentation

**Reference**, part by part:
[the route editor](docs/reference/route-editor.md) ·
[what a route is like](docs/reference/route-facts.md) ·
[handing the routes on](docs/reference/handing-on.md) ·
[DNT's trail base for others](docs/reference/trailbase.md) ·
[discontinued, not published, withdrawn, manual](docs/reference/route-states.md) ·
[the front page](docs/reference/front-page.md) ·
[signs](docs/reference/signs.md) ·
[issues](docs/reference/issues.md) ·
[reports](docs/reference/reports.md) ·
[photos](docs/reference/photos.md) ·
[GPX tracks](docs/reference/tracks.md) ·
[who owns the ground](docs/reference/landowners.md) ·
[who manages the land](docs/reference/authorities.md) ·
[DNT's trails without a route number](docs/reference/unnumbered.md) ·
[who maintains, and who to ask there](docs/reference/contacts.md) ·
[the huts](docs/reference/huts.md) ·
[the trail networks near the towns](docs/reference/networks.md) ·
[the route card](docs/reference/route-card.md) ·
[the area map](docs/reference/area-map.md) ·
[planning](docs/reference/planning.md) ·
[seasons](docs/reference/seasons.md) ·
[working together](docs/reference/working-together.md) ·
[an assistant](docs/reference/assistant.md) ·
[admin](docs/reference/admin.md) ·
[Norwegian glossary](docs/reference/norwegian-glossary.md) ·
[development and setup](docs/reference/development.md)

**Decisions**:
[ADR-001](docs/architecture/ADR-001-amendments-to-v3.md) amendments to the
build plan ·
[ADR-002](docs/architecture/ADR-002-places-access-points-connectors.md)
places, access points and connectors ·
[ADR-003](docs/architecture/ADR-003-owned-routes-and-crossings.md) owned
routes, and crossings over water ·
[ADR-004](docs/architecture/ADR-004-how-operations-hangs-on-the-routes.md)
how operations hangs on the routes ·
[ADR-005](docs/architecture/ADR-005-features-roles-and-flags.md) features,
roles and flags ·
[ADR-006](docs/architecture/ADR-006-seasons.md) seasons ·
[ADR-007](docs/architecture/ADR-007-sign-in-for-assistants.md) sign-in for an
assistant

**Architecture and plans**: [schema](docs/architecture/schema.md) ·
[REST contract](docs/architecture/api.md) ·
[the MCP server](docs/architecture/mcp.md) ·
[sources](docs/architecture/sources.md) ·
[deployment](docs/architecture/deployment.md) ·
[task plan, decisions and risks](docs/architecture/plan-and-risks.md) ·
[build plan v3](docs/plan/build-plan-v3.md) and its
[start prompt](docs/plan/claude-prompt-v3.md) ·
[the assessment of v1](docs/architecture/current-state.md) ·
[to do](docs/TODO.md)

## Licence

The code is under the Apache License 2.0 (`LICENSE`). The small test
fixtures in `tests/fixtures` are cut from open data: Turrutebasen, Stedsnavn,
Eiendomskart Teig and the road network, © Kartverket and Statens vegvesen,
CC BY 4.0 and NLOD; Kulturminner, © Riksantikvaren, NLOD. None of the data
the tool loads or the data made with it is in this repository. The
screenshots show Kartverket's topographic map (© Kartverket, CC BY 4.0) and
DNT's routes.
