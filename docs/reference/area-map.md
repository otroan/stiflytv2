# The area map

An area's summer routes on one sheet, to print, drawn as the area maps of «Til fots i Norge» (2005) were: a first step
towards making the book from what is here (asked for 2026-12-29). Modules `stiflyt2/ops/areamap.py` and
`stiflyt2/ops/ground.py`. Part of the reference to Stiflyt v2; the overview is the [README](../../README.md).

**Area map, to print** is in an area's overview on the front page, in the summer. A4 to A1, lying or standing as the
area is, or a spread of the book (230 by 195 mm, no heading).

## What is on it

- The area's routes in use in red, each with its number beside it without the area's letters: a whole line where it is
  marked, dashed where it is not or goes over a glacier, dotted over water. Where several run together their numbers
  stand together. A route longer than 25 km has its number again.
- The routes of the areas round it, thinner, with no numbers.
- The huts by what kind they are ([the huts](huts.md)): DNT's red, others' blue. DNT's are there wherever they lie,
  others' within 1.5 km of a route.
- Roads with their numbers, railways, and the names of fjords, lakes, glaciers, mountains and towns, from N250, turned
  as Kartverket has them.

What is written is put where it covers nothing else: the huts on the routes, then the great names, the route numbers,
and the rest where there is room. A route number there was no room for is said above the map on the screen, not on the
paper.

## The ground

Shaded relief from Kartverket's height model at 50 m, lit mostly from the north-west, in soft colours by height, with
N250's woods, glaciers, lakes and towns and the national parks in yellow. It is made for the piece of the map asked for in a few
seconds and kept (`var/raw/n250/ground`). `stiflyt2 areamap ground` fetches N250 and keeps what is drawn of it
(`var/raw/n250/map.gpkg`, 220 MB); the height model is the planner's. Where they are not there, or "Kartverket's map" is
chosen, Kartverket's topographic map in colour is under it, paled.

## A chapter of the book, a trial

**Book chapter, a trial** (`stiflyt2/ops/chapter.py`), beside the area map, is the area as a chapter of the guidebook, on
pages of its size (115 by 195 mm): what the data says of the area in a few sentences, the area map over two pages, the
huts by what kind they are with height, when they are open the summer to come and their beds, and every route with
its number, time, length, climb, grading, height profile and text. A route is told the way its name goes.

The text is the route's own description. Where there is none it is the 2005 edition's, in yellow: to be read over. Where
there is neither it says so in red, as it does for the introduction. Above the page it is counted, with the numbers of the
routes that have none. Not as a draft, neither the old texts nor what lacks is there.

## Over the API

`GET /api/v1/areamap/{area}?paper=A3|A4|A2|A1|book&under=relief|topo`: a page.
`GET /api/v1/chapter/{area}` (`?as=1` for a fair copy): a page.
