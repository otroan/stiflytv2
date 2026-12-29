# Handing the routes on

What Kartverket is to be told, what UT.no and others are given, where an area stands, and the ids that hold. Part of the reference to Stiflyt v2; the overview is the [README](../../README.md).

## What to tell Kartverket

`stiflyt2 corrections jot` lists what your changes mean for Turrutebasen, and
`--geojson corrections.geojson` (with `--srid 25833` for UTM 33) writes them
as a file to hand over; the area section of the viewer has the same list and
file under "For Kartverket". It is the difference between what is yours and
the Turrutebasen that is loaded now, per segment, by Turrutebasen's own
`lokalid` and with the segment's `versjonid`. The summer's routes are told
against Turrutebasen's foot routes (`fotrute`); with `--season winter` (in the
editor: with the winter chosen; over HTTP `?season=winter`) DNT's winter
routes are told against its ski trails (`skiloype`), where they are kept, in a
list and a file of their own. Each correction says its `layer`. A winter
route's line is its normal line; there `merking` SM (staked for the season)
is marked as much as JA, SM is what is asked for where a stretch is said to be
staked, and the ski trails keep no `gradering`:

- a line that has moved more than 1 m, as proposed and as it is now;
- `merking`, `skilting`, `rutefolger` or `vedlikeholdsansvarlig` that differ.
  Both only where a route of yours whose number stays runs along the
  segment: where none does (a route has left it, or is discontinued or not
  published), only its numbers are asked off;
  Where you say that nobody maintains a route or a stretch of it and
  Turrutebasen names somebody, Kartverket is asked to take them off: a
  route made from Turrutebasen starts with who Turrutebasen has, so nobody
  is something a person has said. An association spelt otherwise
  ("DNT | DNT Oslo og Omegn" for "DNT | DNT Oslo og omegn") is the same
  association, and is not told;
- a segment that is no stretch at all: a few metres that begin and end at
  the same junction;
- a `rutenummer` to take off a segment the route no longer uses, or to add
  to one it now runs along; a segment to add where you joined two ends,
  once for all the routes that run along it. A stretch that no route uses
  can be taken away (`DELETE /api/v1/owned/stretches/{id}`), one that came
  from Turrutebasen too: its numbers are asked off as for any segment a
  route has left. Finding a way does not offer that segment again; added
  to a route by its segment, it becomes a stretch anew;
- a `rutenummer` to take off every segment of a route you have withdrawn,
  where other routes of yours run over (95 % of) what it ran over: a misspelt
  number such as jot03 beside jot3, or one route under two numbers. A route
  withdrawn that nothing else of yours covers is a route left to others, and
  asks for nothing, unless you said why when you withdrew it: then its
  number comes off wherever it is. Nor does one that gave its number to
  another route of yours first (a long trail, hed1, whose number is the
  book's route's again): the trail may stay in Turrutebasen;
- a `rutenavn`, for a route you have said is done;
- a route laid out here that Turrutebasen has no number for (one route
  divided in two, hul3 into hul3a and hul3b): its number on every segment
  it runs along, a segment where it has made one, its name, and who
  maintains it. Not while its number is provisional (one with a /).

What of a route lies abroad (outside Norway's outline, see the planner) is
never told: Turrutebasen is Norway's.

Nothing is stored: when Kartverket has made a change and it has been
imported, that line is gone from the list.

## Routes to hand on

Corrections for Kartverket are told per Turrutebasen segment. For UT.no and
others who read whole routes, `stiflyt2 routes export routes.geojson`
(`--area jot`, `--changed` for only those that differ from Turrutebasen,
`--srid 25833`) writes one feature per route: its line, drawn unbroken
through its junctions, code, name, the places at its ends, who maintains it,
grading, lengths, what it climbs, its number on UT.no where that is known,
and the changes from Turrutebasen that touch it. The
feature id is the route's own id, the same from one export to the next. The
same file is behind "For UT.no" in the area section
(`GET /api/v1/routes.geojson?area=&changed=&srid=`). All of it at once, both seasons, with the
stretches, places and notices, every night as a GeoPackage and as SQL for
PostGIS: [DNT's trail base for others](trailbase.md).

## Where an area stands

`stiflyt2 report jot` (`--json` for the same as data) and the area section of
the viewer give the report for an area: how many routes are yours and
reviewed, kilometres of route and of ground, over water and glacier, not
marked, who maintains how much, places, and the to-do list in groups.

The report checks that the network hangs together. It reads the graph your
routes and places make and reports spots where the map looks joined and the
graph is not: an end that stops short of another stretch (within 50 m), an
end or junction lying on a stretch that is not divided there, two stretches
crossing without a junction, routes that hang together but not with the rest
of the area, and ends at no place. A spot counts only when the way round on
foot is much longer than the gap, so a knot of lines beside a junction they
all hang in is left alone. In the viewer each spot is an orange ring.

`stiflyt2 places make` makes a place of every proposed hut and parking place
that is not one yet (`--area jot` for one area). Those are marked as not
reviewed and follow their proposals until you review or change them; what you
have reviewed, changed or withdrawn is left alone.

Every area side by side: "Every area side by side" under the list of areas in
the page, `stiflyt2 report` with no area, or `GET /api/v1/report`. Above the
list of areas the page has a choice of whose routes to show: everybody's, or
only what one maintainer looks after (it starts with `STIFLYT2_HOME_MAINTAINER`,
DNT | DNT Oslo og omegn unless set, and is remembered per browser). The choice
narrows both the report and the list of areas.
Per area, the kilometres of **ground** its routes cover and how much of that
is marked, for Turrutebasen as it is and for what is yours. Ground, not route
length: a stretch that several routes share is counted once in an area (a
stretch that routes of two areas share counts in both, and once in the sum).
Yours is the routes in use; discontinued ones are left out. With
`--maintainer "DNT | DNT Oslo og omegn"` only the ground that maintainer is
said to look after.

Names of maintainers are compared without case, without spaces at the ends
or doubled, and without the "DNT | " some of them begin with, so the ways
Turrutebasen spells one association are one (`domain/whose.py`). Many
routes all over the country say only "DNT". Such a route counts as DNT Oslo
og omegn's where the routes it meets name DNT Oslo og omegn and no other
association (decided 2026-11-20): in Femundsmarka and Rondane they lie among
its routes, in Hardangervidda some lie among other associations'. A route of
yours that says only "DNT" and meets others' routes is listed with "Whose?",
for a person to judge. The same rule chooses what "Make the clean lines
yours" makes, with a maintainer chosen: only their routes, and the huts and
parking places where those end (`POST /api/v1/areas/{area}/places` and
`…/routes`, both with `?maintainer=`).

## Ids that hold

A route, a junction, a stretch and a place each have an id that stays while
they are moved, re-laid or renamed. When an id does end (junctions joined, a
stretch divided, a route taken into another) it is recorded what came
instead. `GET /api/v1/current/{route|node|edge|place}/{id}` says what an id
stands for now: `current`, `replaced` (follow `now`), `divided` (several: a
person chooses) or `gone`. Earlier codes and names are kept:
`stiflyt2 lookup jot46/2` and `GET /api/v1/lookup?q=` find a route or a place
by what it is called or was called before.

Changes are accepted only when `STIFLYT2_EDITOR` names the author.
