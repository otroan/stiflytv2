# Planning: a walk, and a trip for work

The route planner, and trips that cover routes for inspection or marking. Part of the reference to Stiflyt v2; the overview is the [README](../../README.md).

## Trips for work: a feature of its own

For whoever is to inspect or mark some routes: say which, and get a trip on
foot that walks every stretch of them with as little as possible walked
twice, cut into days that end at huts. It is the first part built as a
feature behind a flag ([ADR-005](../architecture/ADR-005-features-roles-and-flags.md)):
nobody has it until it is given.

    stiflyt2 access give you@example.org trips              # one person
    stiflyt2 access role editor --features routes,signs,trips   # or everybody with a role
    stiflyt2 access feature trips all                       # or everybody who is let in

With it, the front page has **A work trip** under **Plan**. Choose an area, and
either every route in use there or the ones you tick; say where it begins
(or leave that to it), how many hours of walking a day is, and whether you
carry a tent, cross glaciers, or want to end where you began. "Plan the trip"
gives the days: from where to where, how far, the climb, the walking time by
Naismith's rule with no rests, and which of the routes each day covers. Each
day is a line in its own colour on the map, ending at its number, and can be
taken out as a GPX file, alone or with the others.

Each day comes with **walking instructions**: "Along bre59 to Skålabotn,
6.2 km", "Back the same way along bre59 to Stølsdalen", "Along
Sognefjellsvegen, the road Fortunsdalen and a path to Ormeli". What is
walked a second time is dashed on the map, and the GPX file carries the
instructions too.

**Between routes** (on unless unticked) it may also go along whatever other
paths and roads are loaded: FKB paths, NVDB roads, and OpenStreetMap's
paths, tracks and footways (not via ferratas, nor what OSM calls demanding
or difficult alpine walking). That is from where it begins to the routes,
and from the end of one route to another, where that saves walking back the
same way. Lines from different sources are joined where an end lies within
10 m of another line. They are looked for only within 1.5 km of the routes
of the trip and of straight lines between their ends, and not at all in
trips of more than 150 km of route (a whole area). A path or road that lies
along a route is the route itself, mapped: the route is walked there. Their
heights are not known, and they are timed as flat ground.

A plan is worked out and kept nowhere, so what of OpenStreetMap is in it is
a produced work under ODbL, which may be shown and handed out with a credit:
each plan lists the sources of what it walks off the routes (`credits`), in
the page and in the GPX file. Laying or snapping your own routes onto
OpenStreetMap is another matter, and is still not done (`docs/TODO.md`).

How it is worked out (`src/stiflyt2/ops/trips.py`): the stretches to cover
are joined into one piece along the shortest ways between them; junctions
where an odd number of them meet are paired off (nearest first, then pairs
swapped wherever that is shorter), and where it begins and ends is chosen
in the same pairing, as what leaves least to walk twice; the way between
each pair is walked once more; then all of it can be walked in one go, and
is cut into days at huts. Covering given stretches with the least walking
is the Rural Postman Problem, which is NP-hard: this is a good answer, not
always the best one. A day may run up to an hour over to reach a
hut; where none lies within that, the day ends at a junction and says so (a
night in a tent, or a day to walk on from). It says what it leaves out:
routes no way on foot leads to, and what lies over water or ice.

It reads the routes and keeps nothing. On the routes as they stood on
2026-11-19: bre2, bre3 and bre59 from Fortun come out as three days and 40
km (8.6 km of it by road to Ormeli); three routes at Gjende (jot2, jot6,
jot88) from Gjendesheim as three days and 37 km; all of Jotunheimen as 39
days. A few routes take some seconds, as the paths and roads round them
are read. A whole area in one trip is not how anybody walks, and many
of its days end where there is no hut: it is meant for a handful of routes.

Over the API: `POST /api/v1/trips/plan` with `routes` (codes) or `area`,
and `start`, `hours`, `tent`, `over_ice`, `back_to_start`, `mapped`. An assistant has
`plan_trip`, which it is told of only when the person has the feature.

## The route planner: a feature of its own

A walk from anywhere in Norway to anywhere, on foot, along DNT's routes as
much as you like. With the feature `planner` (`stiflyt2 access give
you@example.org planner`), the front page has **A walk** under **Plan**:
click the map where the walk begins, then where it ends; each click after
that goes on further, so that the end before becomes a place passed on the
way. Drag a letter to move it. A slider says how much DNT's marked routes are
preferred, from the shortest way to "along DNT's routes" (a route of DNT's
then counts half its length, another marked route 70 %); ferries may be left
out, and glaciers, demanding alpine paths and via ferratas are left out unless
ticked. **From** and **To** can also be searched for by name (Stedsnavn, the
whole country, nearest the map first). The way is drawn in the colours of what
it goes along (DNT's routes, other marked routes, paths, roads, ferries), with
what each adds up to.

**Drag the line** a little (up to 400 m from where it was) to change one part
of the way and leave the rest as it is: only the part between the junctions on
either side of where it was taken hold of is found anew, and no more than 1.5 km
to either side; the way is held where it was by hidden points there. Dragged
further (to another route, another valley), the whole way between the two
points of yours about it is found anew through the spot, without hidden
points: held close by, it would only go out to the spot and back. Let go of within 150 m of a path or road, the
point goes onto it and is passed there; on open ground, or where the line went
across country, it stays exactly where it was let go of, and the way goes to it
and on across country, over the ground (straight, where the line was straight).
The leg is then "as you have laid it" until it is given a way again.

**Rivers.** Where the way crosses a river it says so, and how: by a bridge, by
a ford on a path (OpenStreetMap's ford on the way or on a node of it, where it
crosses a river: a stream is stepped over, as anywhere across country, and is
not told), or wading across country, with the river's name, how far along, and
a mark on the map where the line meets the river (import migration `0028`:
67,500 rivers, 1,390 fords over them, 16,400 bridges over them). A ford counts as 200 m more; ticked to
go round fords, it counts as 10 km, so that a bridge is taken where there is one
and the ford is said to have no bridge near where there is none. Across country
a stream is crossed anywhere; a river drawn as a line only when wading is
ticked (each counting as a kilometre); a river drawn as an area, too wide,
never. Whether a ford can be waded today, or a summer bridge is out, is not
known. Where the lattice's steps go out to a point and straight back (from a
junction to the point it is tied to), the spike is cut off.

**Each leg** between two points of yours goes one of three ways, chosen under
it: **along paths** and roads (and across country where there are none, when
that is ticked), **across country** alone, over the lattice even where there
are paths (round water and rivers, not up cliffs: over the mountain rather than
round it on the path), or **straight**, a sketch. The same holds
for every change: the legs found before are sent back as they were (`kept`)
and only those that changed are looked for, so moving a point, adding one or
taking one away finds only the legs about it. A second slider says whether it keeps **down in the
valleys or up in the mountains**: each stretch knows how high it lies, from the
height model, and how far that is above or below the tree line (taken as 1,100 m
at 60° north, 300 m at 70°); at either end of the slider a stretch up in the
mountains (or down in the valleys) counts up to 40 % less, and one at the other
end as much more.

**Across country** (ticked to ask for it): where there is no path, over open
ground. The network has a lattice for it (`walk.field`, import migration `0027`):
a point every 500 m over land, each joined to its eight neighbours where the
ground between allows, looked at every 50 m along the way: not over the sea,
a lake or a river (OpenStreetMap's water and rivers, rasterised at 100 m), nor
where it is steeper than 35°; over a glacier only when glaciers are ticked;
slower over bog. Each point is tied to the nearest junction of the paths in its
square. A metre across country counts as two on a path, and every metre climbed
or gone down as four more; it is drawn green and dashed, and timed half as slow
again as a path. It knows nothing of the forest, the scree or whether a stream
can be waded: it is a sketch to look at on the map, not a route.

Each leg between two points goes along paths and roads, or **straight over the
ground** where nothing is mapped ("Straight instead"): a sketch, dashed, that
knows nothing of the terrain but its heights, and is timed half as slow again
as a path. A leg no way on foot is found for (across a fjord with no ferry, a
point more than 10 km from any path) is drawn straight too, and says why; a
leg more than 2.5 times as long as the crow flies, and 5 km more, says that,
so that it may be drawn straight instead.

Then the heights: from Kartverket's national height model kept here at 50 m
(`stiflyt2 terrain fetch`, 76 tiles, some 400 MB, CC BY 4.0; until then from
the height service, less often on a long way), every 50 m: the climb, the time
by Naismith's rule with no rests, a profile, and days that end at a hut within
400 m of the way (as far as a day of the hours you say goes, or up to an hour
over to reach one; else where the hours run out). On Finse–Haukeliseter the
model says 3,516 m up where the service says 3,490, in 0.3 s instead of 9. It
can be taken out as a GPX file. Whether a hut is open, a bridge is up or a
ferry runs is not known.

It walks on a network of its own, in the schema `walk` (import migration
`0025`), built from OpenStreetMap's extract of Norway, the one fetched weekly
for the import (`src/stiflyt2/ops/walknet.py`), and from a strip of Sweden
and Finland 40 km wide along Norway's outline (`ops/neighbours.py`): routes
of ours end at the border and lead on over it. The strip is cut from
Geofabrik's extracts of the two (some 1.1 and 0.8 GB), fetched only when
Norway's extract is new, with what the network reads (ways one may walk,
ferries, huts, glaciers, water, rivers; not lakes made of several ways), and
the network is built from Norway's extract and the strips together. They
join where OpenStreetMap's ways cross the border. `stiflyt2 planner` says
what it was built from (`norway md5+finland:md5+sweden:md5+strip-1`).
Norway's outline is fetched with each build from Kartverket's counties
(`walk.border`); a stretch of the network whose middle lies outside it is
abroad where its ends or its middle lie outside (`walk.edge.abroad`), and
what of OpenStreetMap's ways lies outside, cut at the border, is kept apart
(`walk.abroad`). Those are lines our routes may be laid on over the border
(Ole, 2026-12-09: the licence is acceptable for now): the route editor's and
the assistant's laying finds its way over them as over the mapped paths,
joining a mapped path's end to them up to 60 m off at the border, and never
over OpenStreetMap inside Norway. What of our routes
lies abroad is not told to Kartverket, and no sign site stands there.

    stiflyt2 planner build [--if-new]     # some 11 minutes and 4.5 GB of memory
    stiflyt2 planner                      # what it was built from, and what is in it

Every way one may walk (paths, tracks, footways, steps, and roads of every
kind but motorways and motor roads; not what says it is closed on foot) and
ferries up to 30 km, cut where they share a node: 3.68 million stretches,
463,000 km. A stretch along a marked route in Turrutebasen, or one of ours,
is said to be (60,000 km), and whether DNT looks after it (29,000 km, by the
maintainers' names). Where a marked route has nothing in OpenStreetMap along
it (12,800 km of them), the route's own line is put in, joined to the nearest
junction within 60 m. Glaciers (`natural=glacier`) and huts
(`tourism=alpine_hut` and `wilderness_hut`, 995 of them) are taken from the
extract too. The nightly job rebuilds it when a new extract has come.

The search is pgRouting's A* (the extension `pgrouting`, which `db/bootstrap.sql`
asks for) over the stretches in a box round each leg, widened once if no way
is found in it. Each stretch costs its length times what it is: a path as it
is, a road more the bigger it is (a trunk road 3.5 times), a ferry three times
its length and 5 km more: a ferry is taken to cross a fjord, not to travel.
Finse to Haukeliseter (120 km) takes a tenth of a second; Oslo to Trondheim
(510–570 km) about eight. Lindesnes to Kibergneset: 3,030 km in 13 s, round
Tysfjorden through Sweden on Nordkalottruta and Padjelanta (Turrutebasen has
the Swedish trails, OpenStreetMap's extract stops at the border), 79,000 m up,
128 days with heights in 4 s. A point clicked off the network begins at the
nearest stretch within 3 km, and says how far off it was. Nothing is kept;
what of OpenStreetMap is in a plan is a produced work under ODbL, credited in
the page and in the GPX file.

Over the API: `POST /api/v1/planner/plan` with `points` ([lon, lat], 2 to 12),
`prefer` (0 to 1), `mountains` (-1 to 1), `across`, `ferries`, `ice`, `alpine`,
`modes` (`paths`, `across` or `straight`; or `straight` as true or false) and `kept` (one for each leg: a leg
as it was found, to be taken as it is) and `snap` (one for each
point); the plan says where its stretches meet (`joints`). `GET /api/v1/planner/near` says how far a spot is
from the nearest path or road; `POST /api/v1/planner/heights` with the plan's steps as `parts` (each
with `coords`, `ferry`, `rough`, `ice`) and `hours`. An assistant has `plan_walk`,
which it is told of only when the person has the feature.
