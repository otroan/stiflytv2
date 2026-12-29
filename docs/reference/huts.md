# The huts

Of what kind each hut is, whose, and when it is staffed (the feature `huts`, modules `stiflyt2/huts.py` and
`stiflyt2/ops/huts.py`). Part of the reference to Stiflyt v2; the overview is the [README](../../README.md).

## Where it is from

A place of ours is a hut or it is not. The rest is read from UT.no's own open pages (decided 2026-12-29):

- **The list** its map loads for everybody (`https://ut.no/api/compact-data?cabins=true`): some 2,000 huts, each with
  its number, position, kind, and whether it is DNT's, Statskog's or neither. One question a night.
- **The page** of a hut (`https://ut.no/hytte/<number>`): its name, when it is staffed, self-service or closed, its
  beds, the key, the association, booking. Read for DNT's huts and those by a place of ours, once a month each: at most
  40 a night, more than a second apart.

Neither is an interface somebody has promised to keep. Where one is not put together as it was, the night's run says
so, and what was read before stands. UT.no's GraphQL API wants a client that UT.no issues, and is not used. A
telephone number or e-mail address on a page is not kept, as some are a person's own: the page says them. What is
damaged or lacking at a hut is not there.

## Which hut a place is

A hut of ours is the one of UT.no's within 300 m with a name like it (without "turisthytte", "fjellstue" and the like),
or within 100 m while its page has not been read. One there with another name is asked about ("The same hut?"). What a
person says goes before: which hut it is, that it is none of them, its kind, and whose it is.

## On the maps

Both maps have the huts as a layer, with a button of its own, by the symbols of DNT and UT.no: a filled house is
staffed, a half-filled one self-service, an open one unstaffed; a fork and knife serves food, a triangle is a day hut, a
tent an emergency shelter, a key is for rent, a cross is closed. Red is DNT's, blue is others', grey is not known. Ours
are shown from far off, DNT's others from zoom 8, the rest from zoom 11. A click says what UT.no says (its openings from today on, the one we are in first; what is over is left out), with the way to its page.

At the foot of an area, for one who changes the routes, **Huts to look at**: those that may be the same as one on
UT.no, those whose kind nobody has said, and DNT's huts that are no places of ours. One of those is made a place with a
click by one who may change the lines, or said not to be on our routes.

DNT's huts are also what a [trail without a route number](unnumbered.md) may lead to.

## Over the API

- `GET /api/v1/huts.geojson`: every hut, with its kind, whose, its place (ours) and its number on UT.no.
- `GET /api/v1/huts?area=fhv`: what there is to settle of an area's: `unsure`, `unknown`, `new`.
- `GET /api/v1/huts/one?place=<id>` or `?number=<n>`: one hut, with what UT.no says.
- `PUT /api/v1/huts/places/{place}` `{"number", "kind", "whose"}`: what is given is said; `null` takes it back (of
  `number`: it is none of UT.no's).
- `PUT /api/v1/huts/{number}/skip` `{"skip": true}`, `POST /api/v1/huts/{number}/place`.
- `stiflyt2 huts fetch [--pages 40]`: the nightly reading.

Kept in `ops.utno_hut` (what was read) and `ops.hut` (what a person says, undone as the rest of operations is; import
migration `0047`).
