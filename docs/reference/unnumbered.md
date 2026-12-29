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

## Which trails, and of which area

A segment of Turrutebasen whose maintainer begins with "DNT" and that has no number of an area (three letters and a
number). It is of the area whose letters alone it carries (`osl`, `fsk`), else of the area of the nearest numbered
route, if that is within 15 km; further off it is of none, and is listed nowhere. An association that Turrutebasen
names without "DNT" is not found. This is worked out with the index (`source_index.unnumbered_segment`), each time
Turrutebasen has changed.

Left out is what a summer route of ours runs within 15 m of for half its length or more. The rest is put together as it hangs
together (within 5 m), one maintainer's at a time. Those that come within 100 m of a hut are first (a hut of ours, or a
"turisthytte" in Stedsnavn), then the longest. A hut that is neither is not known: make it a place of ours first.

## In the pages

On the front page, in an area's overview, and in the route editor: a dashed violet line on the map, with a button among
the map's own that hides and shows it (one choice for both pages), and a list to unfold, **DNT trails without a route
number**. A click on one shows it on the map; a click on the line says what it is.

- **Make a route here** (the route editor, for one who may change the lines): click where the route starts and where it
  goes. Where one ends and the next begins, a person says.
- **Local, not ours**: it is not listed again, all of what hangs together or one stretch. "Said to be local" at the
  foot of the list has them, each with "Not local after all". It is kept by segment, so a trail that is reported later
  is listed.

It is of the summer.

## Who

Looking and saying are both for one with the feature: the editor role has it, others are given it by name. One limited
to some areas says only of theirs (ADR-010).

## Over the API

- `GET /api/v1/unnumbered?area=fhv`: `trails` and `local`, each with its huts, the nearest name, its maintainer, the
  codes it has in Turrutebasen, its length and its segments with their lines.
- `PUT /api/v1/unnumbered/local` `{"segments": [...], "local": true}`: `false` takes it back.

Kept in `ops.local_trail` (import migration `0045`), undone as the rest of operations is.
