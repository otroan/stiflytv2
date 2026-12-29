# The winter: when the routes are staked and open

When each winter route is staked and open, winter by winter, and the GPX tracks it was staked by (the feature
`winter`, module `stiflyt2/ops/winter.py`; M1 of the [review](../plan/review-2026-12.md), ADR-006 "What is left").
Decided 2026-12-22: the area contact keeps the days here, and UT.no is to read them from the
[trail base](trailbase.md); until it does, they are put into UT-admin as well.

## A winter, and what is said of a route

A winter is named by the year its spring is in: the winter 2027 is staked in February 2027 and closed after Easter
(from July a day is of the next winter). For each winter route and winter: the day it was **staked**, from when it is
**open** and until when, and **a word** (staked as far as the lake only). Each winter's is kept apart, so last year's
days stay as they were.

Where a route stands on a day: **open** (from its opening day, until its closing day), **staked** (staked, not open
yet), **not open yet** (a day is said, not reached), **closed** (after its closing day), or **no days said**.

## In the pages

On the front page, in the winter (❄ in the red band), an area's routes each say where they stand, and below the list
**The winter 2027** says how many are open, staked, not open yet and closed, with every winter route and its days.
One with the feature ticks the routes (or "Choose all"), says the days, and keeps them for all the routes ticked at
once; a field left empty is not changed, and "Take it away" takes away what is said of them that winter. "Undo" takes
back one's latest change in operations.

A winter route says this winter's days, the tracks it was staked by, and the winters before; one with the feature
says its days there too.

**The map** in the winter draws each line by where its routes stand (the best of them, where several share it): open
in the winter's blue, staked a lighter blue, not open yet paler still, closed grey, and pale grey-blue where no days
are said; the fold says what the colours are. The fold has a day to show: today, or another, as "where they stand on
1 March"; the list and the map are of that day. The tiles are asked for with the day (`&on=`), and their mark changes
when what is said of a winter route does, so the browser keeps a day's tiles and no older ones.

## The year's staking tracks

The people who stake the routes hand in a GPX track of where they went. Added among the tracks (the feature `tracks`),
a track in the winter says the winter routes it follows; one with the feature `winter` ties it to them, one at a time
or all. A route not said to be staked that winter is then said to be staked the day the track was walked. Where the
normal line has moved, the route responsible lays it on the track in the route editor ("Lay it on a GPX track").

## The winter's signs

Among the signs (**Signs**, with ❄ chosen) are the winter's: on posts of their own, worked out from the winter routes as
the summer's are ([signs](signs.md)).

## The staking map

**Staking map, to print** («kvistekart», in the fold of an area's winter) is a sheet of the area's staked routes, after
DNT's own of 2022: DNT's in red and others' in blue, with the kilometres from hut to hut and to where routes part, the
huts by what kind they are ([the huts](huts.md)), and the winter routes of the areas round it, thinner, on Kartverket's
grey map. A4 to A1, lying or standing as the area is. With a day it is of that day: a route said not to be open is
dashed grey (one with no days said is drawn as ever, and it says how many), and a hut is what UT.no says it is that
day. Names are put where they cover neither each other nor a symbol, the huts on the routes first, and left out where
there is no room: a larger paper has more. Module `stiflyt2/ops/stakingmap.py`.

## Who

Looking is for everybody let in. Saying is for one with the feature `winter`: the editor role has it, and the area
contact is given it by name (`stiflyt2 access give <email> winter`). One limited to some areas says only of their
routes (ADR-010). Every change is an event of operations, undone as the rest is.

## Over the API

- `GET /api/v1/winter/periods?area=jot[&winter=2027][&on=2027-03-01]`: the area's winter routes, each with its days,
  where it stands, and the tracks it was staked by; `counts` by state.
- `PUT /api/v1/winter/periods` `{"routes": [...], "winter": 2027, "staked_on", "opens", "closes", "note"}`: what the
  body has is set, `null` takes it away, what it leaves out stays.
- `GET /api/v1/winter/routes/{route}`: this winter and the winters before.
- `GET|POST /api/v1/winter/tracks/{track}` (`{"routes": [...], "winter"}`), `DELETE /api/v1/winter/tracks/{track}/{route}`:
  what a track is the staking of; tie and untie.
- `GET /api/v1/winter/map/{area}?paper=A3[&on=2027-03-15]`: the staking map, a page.
- `GET|POST /api/v1/winter/undo`.

Kept in `ops.winter_period` and `ops.staking_track` (import migration `0042`).

## Not yet

The winter's days in the morning e-mail; a staking map of several areas on one sheet.
