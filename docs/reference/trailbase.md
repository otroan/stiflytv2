# DNT's trail base for others

DNT's routes as they are here, every night, as a file to take in: for UT.no and others. Part of the reference to Stiflyt v2; the overview is the [README](../../README.md).

## What it is

Whatever Kartverket takes into Turrutebasen, the routes here are DNT's own,
put right: the feature `trailbase` hands them on, made every night after the
heights (`deploy/refresh-nightly.sh`, `stiflyt2 trailbase build`):

- `dnt-trailbase.gpkg`: a GeoPackage, read by any GIS;
- `dnt-trailbase.sql.gz`: the same as SQL for PostGIS. Loaded with
  `gunzip -c dnt-trailbase.sql.gz | psql -d yours`, it makes the schema
  `dnt_trailbase` once and its tables anew every time, so the next day's file
  is loaded over the day before;
- `about.json`: when it was made, the version of what the tables are, the
  licence and what to credit, how many of each, and the files' SHA-256;
- `SHA256SUMS`, for `sha256sum -c`.

The latest 14 days are kept (`settings.trailbase_dir`, `var/trailbase`),
`latest` being the newest. Where a bucket is set up they are kept there
(`trailbase/<day>/`), and on the disk only the newest day's files and what each
day was (`about.json`, the checksums): an older day is fetched straight from
the bucket, by a link that holds for a few minutes (the API answers 307, so
`curl -L` and the like follow it). Lines are in EPSG:25833 (UTM 33), as
Turrutebasen's.

## The layers

- **route**: every route of both seasons (`season` summer or winter), in use
  and discontinued (`state`; `discontinued_since` and `_why`), as one line, its
  id the same from day to day: code, name, the places at its ends, who
  maintains it, grading (set, or by its length and climb: `grading_from`),
  lengths on foot, over water and over glacier, what it climbs and its
  walking time each way, its descriptions, its number on UT.no, its numbers in
  Turrutebasen and what differs from there. **`checked`** says whether a
  person has said the route is done: one that is not is handed on all the
  same, so flagged. A route that is not to be published, and a sketch, are not
  in it. A winter route says this winter's days as the area contact keeps them
  here ([the winter](winter.md)): `winter` (the year its spring is in),
  `staked_on`, `opens`, `closes`, each empty where nothing is said.
- **route_abroad**: what of a route lies abroad, on OpenStreetMap's ways. Under
  the ODbL (© OpenStreetMap contributors), not CC BY: kept apart, and not in the
  routes' lines.
- **stretch**: every stretch in Norway a route runs over: what kind of ground
  (trail, road, glacier, water …), marked and signed where that is known, who
  maintains it where it says so itself, and the routes on it. A stretch's id
  holds until it is divided or joined.
- **place**: huts, parking places, edges of glaciers and the other places
  routes end at, where the building or the place is, with `checked`.
- **arrival_point**: where routes arrive at each place (`main` for the one
  distances are measured to).
- **notice**: what walkers are told, in force or to come: a route closed or a
  warning, from and until, on which routes, at a spot or along parts.
- **about**: one row: what the file is.

Not in it: who changed what, the history, who owns the ground, the issues kept
for the work, the manual list, anybody's name or address.

## Licence

CC BY 4.0, crediting: "© Den Norske Turistforening (DNT), CC BY 4.0. Built on
Kartverket's Turrutebasen, FKB-TraktorvegSti, place names and heights (CC BY
4.0), and Statens vegvesen's NVDB (NLOD)." The layer `route_abroad` is under
the ODbL 1.0.

## Who gets it

At first agreed users, each listed with a token of their own and the feature
given them; later everybody, when the feature is said to be for all
(`stiflyt2 access feature trailbase all`). Over HTTP:

    GET /api/v1/trailbase                                   # the days, what is in each, the files
    GET /api/v1/trailbase/latest/dnt-trailbase.gpkg         # or .sql.gz, about.json, SHA256SUMS
    GET /api/v1/trailbase/2026-12-20/dnt-trailbase.sql.gz   # a day of the latest 14

with `Authorization: Bearer stf2_…`. On the server: `stiflyt2 trailbase list`.

## To come

An API that answers by area and by what has changed since a time (OGC API –
Features), the huts' state and opening times from UT-admin, bridges and
summer bridges: see
[the TODO](../TODO.md#dnts-routes-for-others-an-open-trail-base-asked-2026-12-20).
