# The front page

Where everybody comes in: the areas, the routes, the parts and the lenses. Part of the reference to Stiflyt v2; the overview is the [README](../../README.md).

## The front door: areas and routes

`/` is where everybody comes in, whatever their role (`static/drift.html`).
It shows what there is and changes nothing about a route; the
[route editor](route-editor.md) is at `/ruter`. They are one service with one sign-in.

- **The areas** that have routes of yours in use, each with how many routes
  and how far they go. In use means not discontinued and not kept back from
  publishing. Your areas (the profile) come first; then the areas by the
  associations that maintain their routes: the ten with the most kilometres
  of route first, each with an arrow to unfold it and your association
  unfolded (the one in your profile, else the one with most routes in your
  areas, else the largest; it is among them even if it is smaller), then the
  other associations folded under "Other associations", where an association
  with one area is one line and one with several a group of its own. An area
  several share (Hardangervidda) is under each, with how many of its routes
  each has there ("59 of 99 routes"). `owned/areas` says, per area, the
  associations (`associations`, each once however the routes spell it, with
  how many routes and how far its stretches of them go on foot, `route_m`,
  each route walked for itself). With no area chosen, a click by an area's routes on the map (or on its name, written there from far off) opens it: the nearest within 60 pixels is meant, and stands out with its name while it is pointed at. In an area, a click on a route of another offers the way there. Pointing at an
  area in the list (with the mouse, or the keyboard) makes its routes stand
  out on the map in yellow, as pointing at a route does, the routes added to
  it from another area's letters too.
- **One area**: what its routes add up to, then the routes. Kilometres of
  route (each walked for itself) and of ground (a stretch that routes share
  counted once), how much of the ground is marked, over glacier and over
  water, the highest and the lowest the routes go and on which route, how
  many routes there are of each grading (and how many of those gradings
  are worked out from length and climb because nobody has set one), the
  places the routes pass by kind, and the sign sites and signs. The list
  has code, name, length and grading, and a field to find a route in.
  Pointing at a row shows the route on the map; a click on a route on the
  map opens it, and asks which where several run together. Under the list,
  "Discontinued (n)" unfolds the routes that are given up in the terrain and
  kept for their history, each with its length and since which year: they are
  counted in none of the numbers and are not drawn on the map, except the one
  that is open. Looked for by code or name in the field, they are shown.
- **One route**: length, what it climbs and the time each way, grading, the
  height profile (pointing at it shows the spot on the map), the
  description, its page on UT.no where that is known, "Open in the
  route editor" (`/ruter?yours=<id>`), the route card, and **GPX**: the
  route as a file for a navigation app or a GPS (below). A discontinued route
  says so first, with since when and why, and is drawn grey and dotted.

### A route as GPX

`GET /api/v1/owned/routes/{id}/gpx` gives the route as a GPX 1.1 file, to
download: its line in the order it is walked, as one track. Where the heights
of all of it are known, the track is the height profile's points (some metres
apart), each with its height (`<ele>`); else the stretches' own points. A boat
leg breaks the track, as the gap between the pieces of a route in pieces does.
The places it passes are waypoints, where the places are. The description
says its length, climb, grading and who maintains it, in the language asked
for. The file is named after its code and name (`bre47-Navarsete-Fivla.gpx`).
On the phone the route's sheet hands it to the phone's share sheet (a
navigation app, Files, mail): see [the field page](field.md).
- **Signs** are a part to choose: the tab "Signs", the line about signs in
  the area's numbers, or a click on a sign post on the map. The order's
  basket is there only among the signs.
- **Sign posts on the map**: among the routes, the issues, the reports and
  the photos every sign site is a small post with a board, standing on its
  spot and over the photos taken there and the issues reported there; the
  board has the colour of what goes on at the site (on the order, waiting
  to be put up, no signs), as the circles among the signs have. Pointing at
  one says its name and what hangs there; a click on its board opens the
  site among the signs. A button among the map's own hides and shows them,
  as the photos' does, and the choice is remembered. An issue reported
  within 60 m of a sign site names the site, with what hangs there and a
  way in to it.
- **DNT's trails without a route number** ([more](unnumbered.md)), in an
  area's overview, for one who has the feature: a dashed violet line, and a
  list at the foot of the area. The layer and the photos are the route
  editor's too (`static/maplayers.js`).
- **Layers of their own, whatever part is shown**: the area's photos and
  its GPX tracks ([tracks](tracks.md)), for one who has them, and the
  heritage sites each have a button among the map's own that hides and
  shows them, and the choice is remembered. Heritage sites (Riksantikvaren's, as the
  route editor draws them, from zoom 12) lie under everything else: a site
  filled, and the zone kept clear round it dashed. Pointing at one says
  what it is; a click on one, where it is on no route and means nothing
  else, gives the way to what Riksantikvaren says of it. The choice for
  the tracks and for the heritage sites is the route editor's too, which
  has the same two buttons among its map's own.

The address says where one is, so a view can be linked to and the browser's
back goes back: `/?area=bre`, `&route=bre8`, `&view=signs`, `&site=…`. With
no area in the address, the page opens at the area last looked at.

Behind it: `GET /api/v1/owned/areas` and `GET /api/v1/owned/areas/{area}`
(`domain/overview.py`), and for a route the same as the editor uses. The
height profile is one piece of code for both pages (`static/profile.js`,
`profile.css`), as the base map is (`static/basemap.js`).

Somebody who is only to look is listed as a reader
(`stiflyt2 access add <e-mail> "<name>"`; reader is the role when none is
given). A reader sees all of the above, the signs and the route editor, and
every button that changes something is refused by the server (403). An
assistant gets in only with a token made for the person
(`stiflyt2 access token`); with a reader's token it can look things up, and
every tool that changes something is refused, so is telling what is missing.

## How the routes come to the map

The front page holds none of the routes' lines. It draws the routes of the
season from vector tiles (`GET /api/v1/tiles/owned/{z}/{x}/{y}.mvt?season=&v=`,
layer `routes`): each stretch with the routes in use that run there (`ids`,
`codes_in_use`), the discontinued ones (`gone_ids`), whether none in use does
(`unused`), the areas they are of, also as routes added to an area (`areas`),
and the kind of ground; below zoom 10 the stretches that say the same are one
line, simplified. The tiles are asked for with the mark of
`GET /api/v1/owned/routes.version`, which changes with any change to the routes:
the browser keeps them until it does, and the page asks for the mark once a
minute, so what others change shows. Where an area's routes or a route are
(`GET /api/v1/owned/bounds?season=&area=&route=`) is asked of the server when the
map moves to them. For the whole country a tile of the overview is 20 to 50 kB,
where the lines read whole were 4.3 MB (2026-12-12).

The route editor and the field page need the lines themselves (to pick a
stretch, to find the nearest route), so they read them area by area
(`GET /api/v1/owned/routes.geojson?season=&area=`, with the marks of
`owned/routes.marks?season=&area=` to fetch again only what changed). The area
is a route's code letters or an area it is added to, and the lines include
every stretch of the routes in it. `GET /api/v1/owned/areas` says where each
area lies (`bbox`). The editor reads the area chosen, the area of the route
that is open, and, from zoom 10, the areas the map shows. Below that it draws
the tiles. The field page reads the areas within 20 km of where one stands,
and, from zoom 8, those the map shows.

## English or Norwegian

The pages are in the browser's language to begin with: Norwegian for a
browser set to Norwegian, English otherwise. "EN" and "NO" in the band at the
top choose the other, and the choice is kept in that browser. Numbers and
days follow (1 833 m, 30. nov. 2026). What people have written themselves is
as they wrote it. In Norwegian: the front page and all its parts, the route
editor, what the server says (what a change was, findings, refusals, the
steps of a trip), the route card, the guide and the pages for signing an
assistant in. In English whoever reads it: what the database keeps in words
(a route's history says "Taken back: …" as it was written), what an assistant
is told, and the command line. The words are those
of the [glossary](norwegian-glossary.md); how a text is marked is in
[development](development.md), "The language of the pages".

## Help and About, and the person menu

At the right end of the red band, on the front page, in the route editor and
on the admin page, one's initials in a ring open the **person menu**: who one
is and as what, and what one may change where it is limited; then the pages
that are one's own (Admin, Assistants, On the phone, for one who has them),
Help, About Stiflyt, and Sign out. A click elsewhere or Escape closes it. The
stone and the name in the band lead to the front page. **Help**
(`/hjelp`) says what Stiflyt is, what each page is for, what the roles may do,
and answers what people ask (why a change is refused, what "done" and a
sketch are, how the signs and walking times are worked out, how to report
something wrong in the terrain). **About Stiflyt** (`/om`) says what is
running: the version and the commit it was built from (`deploy/stamp.sh`
writes `src/stiflyt2/build.json` when the code is copied to the server), since
when, who made it (`STIFLYT2_ABOUT_MADE_BY` in the server's `.env`), the
source code and its licence, the sources the map is made from with their
licences and when each was last fetched, and what it runs on: PostgreSQL,
PostGIS, GEOS, PROJ, Python, the libraries the pages load in the browser, and
every Python package installed, those Stiflyt asks for itself first
(`GET /api/v1/about`). Both are in English and Norwegian, as the guide is.

## The front page's parts

At the top, three parts: **Routes**, **Signs** and **Plan**. Under Routes, the
lenses the routes are looked at through, each a feature of its own and there
only for one who has it: **Overview**, **Issues**, **Reports**, **Photos**,
**Owners**. A lens chosen with a route open keeps it open, seen through that
lens (its reports, its issues, the properties it crosses first). Under Plan,
**A walk** (anywhere in Norway, of no area) and **A work trip** (covering the
routes of an area). Each part goes back to the lens last used in it; a row with
only one choice in it is not shown.

Beside the parts, a **search** ("/" goes to it): a route of ours by its
code, its name or a place it passes (in any area: `GET /api/v1/search/routes?q=`;
those in use first, then those that are discontinued, which say so),
an area by its letters, and a place anywhere in Norway by its name (Stedsnavn).
A route opens in its area, in the lens one is in; an area opens; the map goes to
a place and says what it is, and in the planner offers to begin or end the walk
there. Enter takes the first, the arrows choose, Escape leaves it.

## Your areas, and what an area is

An area is the routes whose codes begin with its three letters, and routes
added to it from another area: Breheimen is the bre routes and sun27, which
the same people look after. In an area's list of routes such a route is
marked "from sun"; at the foot of the list, "Routes from other areas" lists
them, and the route responsible adds one by its code or takes it out (Undo
puts it back). The area's issues, reports, photos and a trip of all its
routes have them too; their codes stay what they are. Kept in
`ops.area_route` by the route's id, followed as ADR-004 says (import
migration `0022`).

Each person has a profile: the areas they work with, the first of them the
one the front page and the route editor open with, and whose routes are
theirs (none said: the home maintainer, DNT Oslo og omegn). "Your areas…"
on the list of areas chooses them, and your association; they are listed
first. Reports lists the
routes of that maintainer, and others' apart. Kept in `access.profile`, by
e-mail address. `GET|PUT /api/v1/profile`, `GET /api/v1/areas/added`,
`POST /api/v1/areas/{area}/added`, `DELETE /api/v1/areas/{area}/added/{route}`.

What one may change can be limited to areas and associations (ADR-010). Not
yet: the signs of a route added from another area are still among its own
area's.
