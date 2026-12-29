# DNT's trails without a route number

What Turrutebasen has as DNT's under no route number of any area, by area, for a person to look at (the feature
`unnumbered`, module `stiflyt2/ops/unnumbered.py`). Part of the reference to Stiflyt v2; the overview is the
[README](../../README.md).

## Why

An area is the routes whose numbers begin with its three letters. Where whoever reported a line gave no number,
Turrutebasen gives it a code of its own (`f_19920701`), which says no area, so the line was in no list here. One such
code can be on trails all over the country: it is no route, only a sign that somebody marked something. In December
2026 this was some 10,000 km of trail with DNT or an association of its as maintainer. Most are local trails; some are
routes, or lead to a hut.

## Which trails, whose, and of which area

A segment of Turrutebasen that is DNT's and has no number of an area (three letters and a number). It is DNT's where a
maintainer of it is on DNT's own list of its associations and their local ones, however Turrutebasen spells it, or
says "DNT". The list is DNT's public one (<https://www.dnt.no/dnt-der-du-er/>, 155 names, read 2026-12-29), kept in
`domain/associations.py` with earlier names and common misspellings; a turlag that is not on it is not DNT's.

It is of the area whose letters alone it carries (`osl`, `fsk`), else of the area of the nearest numbered route, if that
is within 15 km; further off it is of none, and is found by its association. All this is worked out with the index
(`source_index.maintainer`, `source_index.unnumbered_segment`), each time Turrutebasen has changed.

Left out is what a summer route of ours runs within 15 m of for half its length or more. The rest is put together, one
association's at a time: what has the same name in Turrutebasen, and what hangs together (within 5 m) where it has none.
First are those within 100 m of a hut (one of our places, a "turisthytte" in Stedsnavn, or
one of DNT's on UT.no: [the huts](huts.md)), then those within 25 m of
a building with a name ("fritidsbolig"), which may be a hut nobody has made a place of ours: "Passes Turisten: a
hut?". Then the longest.

## In the pages

In an area's overview on the front page, and in the route editor: a violet line on the map, with a button among the
map's own that hides and shows it (one choice for both pages), and a list to unfold, **DNT trails without a route
number**. A click on one shows it on the map; a click on the line says what it is. What can be done with one:

- **Make a route of it**: in the route editor (the front page leads there), by one who may change the lines: click where
  the route starts and where it goes. Where one ends and the next begins, a person says.
- **Near route** («nærrute»): DNT's, with its name and association, but with no number, and in no area's numbers. Its
  line is solid, the others' dashed.
- **Not ours**: it is not listed again.

The last two can be said of one stretch only, by a click on it, and are taken back with "Put it back on the list". They
are kept by segment, so a trail that is reported later is listed.

Among the areas on the front page, **DNT trails without a route number, by association** says how far each
association's go and how much of it is in no area. One chosen has all of its trails on the map and in a list. Below it
are the names Turrutebasen has that are not on DNT's list.

It is of the summer.

## Who

Looking and saying are both for one with the feature: the editor role has it, others are given it by name. One limited
to some areas says only of theirs (ADR-010).

## Over the API

- `GET /api/v1/unnumbered?area=fhv` (or `association=DNT Rana og Omegn`): `trails`, `near` and `not_ours`, each with its
  name, huts, buildings it passes, the nearest place name, its association, the codes it has in Turrutebasen, its length
  and its segments with their lines.
- `GET /api/v1/unnumbered/associations`: how far they go by association, and the names not on DNT's list.
- `PUT /api/v1/unnumbered/said` `{"segments": [...], "kind": "near"}`: or `not_ours`, or `null` to take it back.

Kept in `ops.local_trail` (import migrations `0045`, `0046`), undone as the rest of operations is.
