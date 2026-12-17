# Who manages the land

Who manages the land a route crosses («Forvaltning» in the pages). Part of the reference to Stiflyt v2; the overview is the [README](../../README.md).

## What it says

Before work on a route (a work party, a bridge, new marking, staking a winter
route, driving in to supply a self-service hut), those who manage the land may
have to be asked or told. With the feature `authorities` the tool says who
they are, from public registers:

- **Municipalities and counties** (Kartverket's administrative units): the
  municipality decides on driving in the outfield and on building, and the
  county municipality manages the heritage sites. Whether a municipality is in
  the Sami language administrative area.
- **Protected areas** (Miljødirektoratet's Naturbase): national parks,
  landscape protection areas, nature reserves and the rest, each with who
  manages it (a national park board, a protected area board, the county
  governor or the municipality), its regulation at Lovdata and its fact sheet.
- **Reindeer herding** (Landbruksdirektoratet): the districts of the Sami
  reindeer herding area, and the areas licensed outside it (the tame reindeer
  companies of Vågå, Lom, Filefjell, Fram, Hardanger og Voss, Rendal and
  Trollheimen).
- **Wild reindeer** (Miljødirektoratet): the living area and its wild reindeer
  board, and where along the route the herds calve, graze or migrate, and when.
- **Heritage sites** within 150 m (Riksantikvaren's Kulturminnesøk), counted,
  with how many are automatically protected and the county municipalities that
  manage them.

The registers say who and where, not what the rules ask of the work: that is
in the regulations, and with those who manage the land. The tool says no more
than the registers do.

## In the pages

The lens **Authorities** («Forvaltning») among the routes, beside Owners. For
an area it lists who manages land its routes cross, the protected areas first,
each with the routes that cross it, so that a board can be told of a season's
work at once; then the routes, each with the protected areas it crosses. A
route opened there shows, in the order it crosses them, the municipalities,
protected areas, reindeer herding and wild reindeer areas, with where along it
(km) and how far, and the heritage sites near it. A part of it can be asked
for (from km, to km), as where a work party is to be. Pointing at one draws
where the route is in it. A click on the map off the routes says who manages
the land there: a hut, a parking place. The map draws the protected areas
(green, the national parks stronger), reindeer herding (brown, dashed) and the
wild reindeer areas (blue, dotted), from zoom 7.

It works for the winter routes as for the summer's: the season chosen.

The route card has it as a part of its own, "Who manages the land".

As every new feature, it is given to nobody until it is said. Set for everybody
let in when it was built (`stiflyt2 access feature authorities all`, 2026-12-17): the
registers are public and hold nobody's personal data.

## For an assistant

`route_authorities` (a route, or a part of it by km), `authorities_at` (one of
our places by name, or a spot) and `area_authorities` (an area's routes). Told
to say who manages the land, and that the regulation and those who manage it
say what may be done: never what needs a permit.

## Over the API

`GET /api/v1/authorities/along?route=<id>[&from_m=&to_m=]`,
`GET /api/v1/authorities/at?lon=&lat=`,
`GET /api/v1/authorities/area?area=<abc>[&season=winter]`,
`GET /api/v1/authorities/tiles/{z}/{x}/{y}.mvt` (layers `protected`, `herding`,
`wild`).

## The registers

Five sources, nationwide, imported once with `stiflyt2 import authorities` (or
`--only kommuner|fylker|vern|villrein|reindrift`) and brought up to date by the
nightly refresh. See [sources](../architecture/sources.md#who-manages-the-land-verified-2026-12-17).
An area is kept in the index in pieces of at most 256 points, so that a route,
or a tile of the map, is held against the pieces it meets and not the whole
of a national park.
