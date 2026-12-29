# The route editor

Where the routes, the places and the lines are changed (`/ruter`). Part of the reference to Stiflyt v2; the overview is the [README](../../README.md).

## The page

The routes of ours and the sources under them on Kartverket's basemap:
search for places and routes, routes per area, and for a selected route how
much of it lies within 20 m of a mapped path, the heritage sites within 50 m
and the parcels it crosses. Click the map to see what is there.

The page is in English or Norwegian as the front page is, by the same choice:
"EN" and "NO" in the red band ([the front page](front-page.md), "English or
Norwegian"). What the server words itself follows the same choice: what a
change was, the findings of an area, the corrections for Kartverket, a
refusal.

The search at the top finds your own routes first, by their code or part
of their name, whatever their state (in use, discontinued, not published) and
their season: a route laid out here is in no list of Turrutebasen's. A hit of
the other season is opened in its season. After them come Turrutebasen's
routes and the place names.

It also shows where routes start and end. Every route end belongs to an
anchor: a hut or parking place nearby, or the junction where it meets other
routes. An anchor is green when all routes arrive at one spot and orange when
they end apart, with a line from each end to the anchor. Choosing an area
lists its huts and parking places, most scattered first, and marks the routes
that are not one clean line.

The sign posts, the photos, the GPX tracks, the heritage sites and
[DNT's trails without a route number](unnumbered.md) are on the map as on the
front page, each with the same button and the same choice; the open issues are
too, switched among the layers. A click on the board of a sign post says what
hangs there, on a photo shows it large, on an issue says what it is; each is
changed on the front page. What these layers look like is written once, for
both pages (`static/maplayers.js`).

From far off the areas' names are on the map, and with no route open a click by
an area's routes offers the way to it, as choosing it in the list does.

It runs on the server on `127.0.0.1:8100` only, started by hand with
`deploy/viewer.sh start` (also `stop`, `restart`, `status`). It does not
start by itself after a reboot. From your own machine:

```bash
ssh -N -L 8100:127.0.0.1:8100 <user>@<server>
```

and open <http://localhost:8100/ruter> (the front page, `/`, shows the areas,
the routes and the signs: see [the front page](front-page.md)). A selected route is part of the address, so
a view can be bookmarked. The API behind the page is under `/api/v1` and is
described at <http://localhost:8100/api/docs>. It connects as `stiflyt2_api`,
which can read the index but not the stored snapshots. What it reads is read
with a 15 second limit; changes go through a small pool of their own.

## The list and a route

The side shows the list of an area's routes, or one route. Opening a route
puts the list aside; the bar at the top of the route, which stays in view,
leads back ("All routes") to the list where it stood, with the row
that was open marked. The two arrows in the bar open the route before and
after it in the list, as it is filtered.

## Making places yours

A hut or parking place in the viewer is a proposal until you make it a place:
click it and choose "Make this a place". The place then belongs to the owned
data, with an access point for each spot where routes arrive and connectors
joining them. In its panel you can rename it, move its reference point, add
or take out access points and choose the primary one. Every change is
recorded with its author in a changeset; rebuilding the index never touches
it. The model is described in
[ADR-002](../architecture/ADR-002-places-access-points-connectors.md).

**Round a place.** The panel of a place also lists what lies round it and
may belong to it, which is where "every route to the hut ends at the same
spot" and "the hut is there twice" are put right:

- *Routes that end near, but not at an arrival point of the place* (within
  300 m of where the routes arrive). "It is an arrival point" takes the
  junction into the place as it lies; no route is changed. "End … at the
  primary one" carries that route on, or cuts it back, to where the routes
  arrive: it says first what that would do (along which stretches, along
  mapped paths, or straight over a short gap) and asks.
- *Other places near, or of the same name* (within 300 m, or 3 km for the
  same name). "They are one place: take it in" makes the two one: the place
  whose panel is open keeps its name, kind and building mark and takes over
  the other's arrival points; the other is withdrawn, and what pointed at it
  (a sign site, an earlier id) is led on to the one that stays. No junction
  is moved and no route is changed. Open the one you want to keep first.

Which arrival point the routes are measured to is chosen with "Make
primary", and one that is not wanted is taken out, as before. Over the API:
`GET /api/v1/places/{id}/around`, `POST /api/v1/places/{id}/merge/{other}`,
`POST /api/v1/places/{id}/access-points/{junction}`.

## Making routes yours

A route in the viewer is a candidate from Turrutebasen until you make it
yours: select it, give it a code and choose "Make this route yours". Its
segments become owned stretches, shared with any other route of yours that
uses them. Where Turrutebasen files several parts under one code, add the
parts that belong together and join their loose ends: over water (connected,
but never counted as walking distance), over a glacier (walked and signed,
never marked) or on foot. See
[ADR-003](../architecture/ADR-003-owned-routes-and-crossings.md).

`stiflyt2 routes make jot` makes every clean candidate of an area yours in
one go: those that are one line with two ends. They are marked as not
reviewed. Choosing an area in the viewer then shows its to-do list:
candidates in pieces or with extra ends, routes lying far from any mapped
path, routes without a name, temporary codes, and places where routes arrive
at several spots.

An open route is changed on the map itself. Its tools are at the top of its
panel: "Fix the line itself", "Lay out again", "Carry it on
along another line…", "Done with this route" and the form for its name and
the rest; what a change did is said right under its name. Leaving the route
(the list, previous and next, a search, a click on another route's line)
asks first when changes are not saved. Escape closes a popup, lets go of what
is held and leaves "Fix the line itself"; it does not close the route.

There are two ways of changing it, kept apart.

**Changing the route** is what a drag does to begin with. It changes only
which stretches the route uses; no line is moved and no other route changes.

- **Drag an end** (the large dots) to where the route should end. It is
  carried on along the shortest way from the nearest junction of the route;
  let go on the route itself and it is cut back to there. Arrival points of
  places light up while you drag: let go on one and the route ends there.
  Where the way it is carried on runs beside a stretch of another route (within
  6 m, for nine tenths of its length), it is put on that stretch: the stretch
  is divided where the two part, and no line of its own is drawn beside it.
- **Drag the line** to send the route another way: the stretch you took hold
  of gives way to the way round by the spot you let go on.
- **Click a stretch** of the route to take it out or say that someone else
  maintains it there.
- **Click the line of another route** to open that route instead. Where
  several of your routes run on the line, you are asked which, by code and
  name. With changes that are not saved (see [Save or discard](working-together.md#save-or-discard-an-item-of-work)), it asks
  first: save and open, discard and open, or stay.
- **Carry it on along another line…**, a button in the route's panel, and
  then a click on a line the route does not use (a stretch of another route,
  or a line of Turrutebasen): the route is carried on along it. Dragging an
  end onto the line does the same, and shows first what it would give.

While an end or the line is held still for a moment (and a junction or the
line in "Fix the line itself"), the map shows the route
as it would be if you let go there, and the box at the top says it in words:
where it would end, along what, and how much longer or shorter it gets. Where
it cannot be done, it says "Not here" and why. Nothing is changed until you
let go.

**What the pointer means.** A spot on the map means what lies under the
pointer, as wide as it is (about 14 pixels, never less than 10 m or more than
50 m): a junction or an arrival point first, then a stretch of yours, then a
mapped path or road. Zoom in to point more exactly. What lies further off is
not meant: an end let go 100 m beside a path does not jump to the path.

**Fixing the line itself** is asked for ("Fix the line itself"), because a
stretch is shared by every route on it. A badge on the map says so while it
is on.

- **Drag a white dot** to move a junction. Dropped on a mapped path or road
  it lands on it; dropped on another junction the two become one. Dragged
  along one of the stretches that meet there, it is moved along it: that
  stretch is cut back to the spot, and so is any other stretch that leaves
  the junction by the same line (two stretches laid on a path both step
  over to a junction that lies beside it: moved onto the path, neither goes
  out to where it lay and back). Where one other stretch there carries the
  same routes on, from the stretch moved along or from one cut back with
  it, it is carried on along what was cut off, so that those routes go as
  they did (the ends of the rest move along, as anywhere else). After a move the editor offers to lay the stretches that
  meet there on the mapped path between their ends, all at once, saying
  what each would become and which routes that moves
  (`POST /api/v1/owned/nodes/{id}/snap`). And where the change turned an
  arrow on a sign post that somebody has placed, it says so, with the way
  to the post among the signs.
- **Drag the line** to pull it over to a path or road. Only the line near
  where it was grabbed changes.
- **Click a stretch** to lay all of it on the path or road, divide it, say
  what it is (a glacier is signed and never marked), or draw it by hand.

In both:

- **Undo**, a button at the top of the map (and Ctrl or Cmd with Z), takes the
  latest change back, whatever it was: a pulled line, joined junctions, a
  route made, a batch of approved proposals. Pressed again it goes further
  back. It is kept on the server, so it works after the page is loaded again.
  **Redo** beside it (Ctrl or Cmd with Shift and Z) brings back what was taken
  back last, and **Latest changes** lists your changes so that you can go
  back to before any of them in one go: see [Getting out of changes that
  went wrong](working-together.md#getting-out-of-changes-that-went-wrong).
- **Done with this route** says the route is right as it is, and closes it.
  Nothing else marks a route done: changing it does not.

Two parts of one code that were made routes of their own (either side of a
glacier, say) become one: open the one, and under its shape choose "Add" for
the other part. The gap between them then offers "Join over glacier".

Choosing an area lists every route in it, yours or not, with where it
stands: needs work (and what is the matter), to check, done, or not yours
yet. The list can be narrowed to one of those. A route is opened from the
list or by clicking its line; where several routes share the line, the map
asks which. Below the list, folded away: findings in the network, places,
what to tell Kartverket, and the numbers for the area. A route with more than two ends lists each end with its distance
from the fork and offers to take that end out.

The proposed repairs, the odd things to look at, what to tell Kartverket and the route numbers take a while to work
out for a large area (the proposed repairs of Jotunheimen 12 s). They are worked out when the area is chosen. After
a change, a fold that is open is worked out anew; one that is shut shows what it said before, and is worked out anew
when it is opened. The server keeps what it worked out until something changes, so choosing the area again with
nothing changed is quick.

## A route laid out between points

"New route between points" (in the area section) makes a route without a
Turrutebasen candidate behind it: click where it starts and where it goes,
and it is laid along the shortest way over your stretches and Turrutebasen's
segments. More clicks steer it. The way is shown before anything is saved;
give it a code and make it. A segment on the way that was nobody's stretch
becomes yours then, and only then. "Lay out again" in a
route's panel replaces that route's stretches the same way, keeping its code,
name and what is said about it.

A click near a junction or an end means that junction. A click elsewhere
means the spot on the nearest stretch, within 300 m, and the stretch is
divided there: that is how a route stops at a hut that lies beside the middle
of a stretch. Every route that used the stretch then uses both parts. A
stretch can also be divided by hand: click it, "Divide it here". An end
beside a hut that is no place yet offers to make the place.

## What is said about a route

Who maintains a route and its grading belong to the route: "Change name,
code, maintainer or grading" in the route panel sets them once for the whole
route. A stretch says who maintains it only where that differs along the
route (click the stretch, "Someone else maintains it here"). What is physical
stays on the stretch and is shared by every route that uses it: the line,
marked, signed, what it follows. `stiflyt2 routes fill-metadata` gives routes
that say nothing what Turrutebasen has for them.

## The map data of an area

An area rests on mapped paths and roads to lay routes on, and OpenStreetMap
to compare with. Paths and OpenStreetMap are fetched per bounding box, roads
per municipality. The area section says how much of the area each covers.
`stiflyt2 import area ron` fetches what an area lacks: it works out the boxes
from where Turrutebasen's routes with that prefix lie (2 km to spare round each
route, joined where they lie within 5 km of each other: one box where the
routes lie together, `tro-1`, `tro-2`, ... where they lie apart, so that the
land between is not fetched) and the municipalities from the place names along
them. A box the boxes fetched already cover is left alone. What is fetched once is
checked again every night; OpenStreetMap once a week, every box together: it
is cut from Geofabrik's extract of Norway (1.4 GB, made every night), which is
fetched when its checksum says it is new. A service that does not answer is
asked again the next night, and is told apart from a delivery refused as
faulty: it is only warned of when it has not caught up (OpenStreetMap after 8
days, the others after 2). Once it has not answered for one box, it is not
asked for the others that night. With an area chosen the section says, per kind, whether it is loaded,
in part or not, and when it was last checked.

A click on a mapped path, a road or an OpenStreetMap way says where the line
comes from, under what licence, and whether routes can be laid on it.

## Is the graph right?

What signs and distances are worked out from is the graph: every route one
connected line (or a round trip), every end at a place with a name. Three
things watch over that:

- **The shape of a route**: one line, a round trip, in pieces, with extra
  ends, or `doubled`: it runs along two stretches between the same two
  junctions, as where Turrutebasen has two segments for one bit of path. Every
  shape but the first two is in the to-do list, and what can be mended in one
  step is under [Proposed repairs](route-facts.md#proposed-repairs) (the stretch too many taken out, a short
  extra end taken out, pieces lying close joined).
- **Ends and places**: a route's end at no place is in the to-do list, and
  where something there has a name, a place of that name is proposed. Where a
  route steps onto a glacier or off it, a place is proposed too, of the kind
  "Edge of a glacier": somewhere a sign can point to.
- **Odd things to look at** also finds a stretch that stops short of the
  junction it hangs in (a hole in the line) and two places with one name.

`stiflyt2 report jot` gives the shape problems of an area, and
`stiflyt2 checks jot` the odd things.

## A round trip

A route may start and end at the same junction: jot53, from Skogadalsbøen by
Vormeli and round, back to Skogadalsbøen. Lay it out as far as it goes, then
drag its end onto its own start. The hint says "Let go to make it a round
trip"; let go, and the route is carried on to its start by another way than
it came (stretches it does not use, else the mapped paths and roads), with
nothing cut. Let go anywhere else on the route itself and it is cut back, as
before.

A round trip is a shape of its own: nothing in the to-do list is asked of it
for that. It has no ends, so it is not named after them (type a name), and
its ends cannot be dragged nor its line sent another way. Click a stretch and
take it out, and it is a line again, with an end at each side: change it, and
close it again.

## Carrying a route on where no stretch leads

Dragging an end follows your stretches and Turrutebasen's segments to where
it is dropped. Where none leads there, the route is carried on from that end
along the mapped paths and roads instead (the nearest within 150 m of the
drop), and that way becomes new stretches of yours: one for each run of paths
and each run of roads, drawn along the mapped lines and saying which they
follow. It ends at a place's arrival point or a junction of yours if one lies
where it was dropped. Whether the new stretches are marked and signed is not
known until you say so.

**Where the route passes the spot.** Where the route itself passes the spot
nearer than its end does (within 300 m, and at most half as far off), it is
cut where it passes nearest and carried the last bit from there along the
mapped path, when that is a short way: not carried on from its end along the
way it came, out and back. Where no short mapped way leads there from where
it passes, it is carried on from its end as above.

**Straight, over a short gap.** Where the mapped paths and roads do not lead
there either (none at the end, none where you let go, the two not joined, or
joined only far round) and the spot is no more than 500 m off, the route goes
straight to it, as a way laid out between two points does: one new stretch
"in the terrain", for you to say what it is. That is how an end is taken the
last metres to a hut's arrival point, or over a gap in what is mapped.
Further than 500 m it is refused: over open ground or ice a route is laid out
between points. Let go on an arrival point that lies beside the route's end
with no stretch to it, the route is carried on to it the same way.

(Over the API and for an assistant, a position given with no `reach_m` is not
pointed at but stated: a stretch within 300 m or a mapped line within 150 m
of it is what is meant, as before.)

The same holds for the line: dragged to a spot that no stretch leads to, the
route goes there along the mapped paths and roads. That is also tried where
the junction nearest the spot is one the route passes already: the mapped
line under the pointer is what was meant, and "the route already goes there"
is said only when it does. From the spot the mapped
lines are followed towards each end of the route until they meet it; between
those two meeting points the route takes the new way, and before and after it
runs as it did. The stretches it leaves stay for the routes that share them.
This is how one of two routes that Turrutebasen has on the same line is given
its own way (jot4 by Tjønnholet, where jot3 goes over Hestlægerhøe).

A drop that is not on a stretch, and has a mapped path or road clearly nearer
it than any stretch, means that path.

"New route between points" does the same: a click with no stretch near it
means the mapped path or road it was put on, and two points that no stretch
joins are joined along the mapped paths and roads. So a route can be laid
where Turrutebasen has nothing, with a click or two along the way it is to
take (jot1 along Gjende: with only its two ends clicked, the shortest way
over what exists is jot2's, over Besseggen).

A click where nothing at all is mapped (no stretch within 300 m, no mapped
path or road within 150 m) is the point itself: the way goes straight there
and on from it, and such points in a row become one stretch "in the terrain",
at most 10 km from one point to the next. That is how a route is laid over a
glacier or open ground; afterwards the stretch is clicked and said to be what
it is ("Change what it is": a glacier, not marked).

Such a stretch is a line of straights. With its route open its corners
show as small dots, and it is pulled like a rubber band, in either mode
(there is no other way to send it): a corner that is
dragged moves, the line dragged between two corners gets a new corner there,
and a corner let go on the one next to it goes away. It can be pulled up to
10 km at a time; a stretch on a path is pulled 500 m at most, and is laid on
the mapped path where it lands.
