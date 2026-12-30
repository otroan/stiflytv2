# Signs

Sign sites, posts and what each sign says, worked out from the routes; decisions and orders. Part of the reference to Stiflyt v2; the overview is the [README](../../README.md).

## Operations: signs

Operations is what happens to the routes, as opposed to what the routes
are, and never changes a route. The first part of it is signs: the "Signs"
part of the front page (`src/stiflyt2/ops/signs/`, `api/signs.py`,
`static/drift.html`).

**Whose a site is:** an area's sign sites are those along its routes: the
routes whose codes begin with its letters, and the routes added to it from
another area (sun27 in Breheimen, `ops/areas.py`). The sites along an added
route are listed, decided and ordered with the area it is added to, and get
its codes; they are still listed where the route's code says too. A site
says "shared with" another area only where a route meets it that is not the
area's own, by code or by being added.

**The winter's signs** (❄ at the top; built 2026-12-27) are worked out from
the winter routes by the same rules, on posts of their own, as the winter's
junctions are seldom where the summer's are. At a hut both seasons lead to,
the winter's post is another than the summer's: where it stands, what its
signs say and whether there are to be any is said of each season for itself
(`season` in `ops.sign_site`, `ops.sign_post` and `ops.sign`; import migration
`0044`). An order is of one season's signs, and the codes of the sites
(BRE-SS-0001) are one row of numbers for both. One rule is the winter's own:
the end of a route that is at no place has no post, as many are where the
line of the ski trails stops and nowhere anybody arrives. What stands for a
season is asked for with `?season=winter`; the key of a winter's site, post or
sign begins with `v-`, so what is decided about one says its season by itself.
Going on past a near hut, the short stretch that all the winter routes share
at the hut (their ends are carried on to it) is walked in and out again: up to
200 m of it is not "back the way one came" (`STUB_M`). The distance has the same 5 % added as the summer's, though that was measured
on paths.

**Worked out from the routes, each time:**

- A **post** stands where a route ends, where three ways or more meet, and
  at a hut or parking place a route passes. Junctions of one place within
  30 m of each other share a post; a place with junctions further apart has
  a post at each (Nørdstedalseter: one at the hut, one at the junction by
  the road). A person can put a further post at a junction ("Another post
  here") and move signs onto it.
- A site at a junction that is no place has no name. It is told by its
  routes and by what it lies near: the nearest name in Stedsnavn within
  500 m ("Junction of bre19, bre22, bre49, by Åsete"). "Call it Åsete" gives
  it that name, which then goes on the back of its signs.
- A **sign site at another spot** ("A sign site at another spot", then a
  click on a route) is for signs that stand where no routes meet: where a
  path leaves a road, at a bridge. It lies on a stretch of a route, at
  least 15 m from an end of the stretch that has a post (an end of a route,
  a meeting of three ways or more, a hut or a parking place: that junction
  has its own site). Where two stretches meet and nothing more there is no
  post, so a site may stand there: it is put 5 m in on the stretch, where
  its two ways can be told apart (`OFF_END_M`). It has a sign each way along
  every route that runs there, has its code from the start, and can be
  taken away again.
- A **sign** points along one stretch out of the junction, to the next hut
  or parking place on a route that leaves that way, or to where that route
  ends if it ends first. Never past a hut, never to a junction on the way.
  Routes that go the same way to the same place share a sign. Two routes
  that set out along one stretch and reach the place by different ways have
  a sign each, with its own distance (from Sota sæter to Nørdstedalseter:
  bre8 over the glacier, bre9 round it), unless the two would say the same
  on the wood (from Arentzbu to Hyrnavollen, bre21 and bre62 are both
  15 km: one sign).
- **Over the border.** A route that ends at the border (Turrutebasen is
  Norway's) can say where it leads on to past the place at that end, and how
  far on from there (`PUT /api/v1/owned/routes/{id}/onward` with the place,
  `to` and `metres`; `DELETE` to take it back): fem9 ends at the border by
  Reva and leads on to Skedbrostugan. Its signs pointing to that place then
  say Skedbrostugan and the whole distance, and are the same signs as before
  (what is decided about them follows). Two routes that end at one border
  place and lead on to different places (fem24a to Vauldalen, fem24b to
  Fjällnäs) have a sign each, told apart by a route of each. How far on is
  worked out over the planner's network, which goes 40 km over the border
  (see the planner), or said by a person.
- **On past a hut that is near**, at an end point only: a post at a place
  where a route ends, never a junction on the way, and never the edge of a
  glacier (which is not walked on from, nor pointed on to, either). Where the place a sign
  there points to is under 5 km off (as the sign says it), people walk the
  next stage too, so the post also points on to where the signs at that
  place point: the same way,
  the whole distance, as long as that is under 25 km, is not back the way
  one came, and is not somewhere the post points to already (decided 2026-11-17, from the post at Viva: Sprongdalshytta 2,5 km, and on to
  Arentzbu 19 km and Sota sæter 22 km; Slæom would be 26 and is left out).
  Such a sign says past which place it leads. `NEAR_KM` and `ONWARD_KM` in
  `ops/signs/common.py`. In Breheimen that is 6 signs at 3 of 62 sites, in
  Jotunheimen 25 at 10 of 113; one that is not wanted is taken out.
- A **name sign on top** ("A name sign on top" on a post): a sign with the
  name of the place and no arrow, for where nothing else says where one is.
  The exception, so a person says which posts have one. It is ordered with
  the post's other signs.
- A **destination by hand** ("Another destination" on a post, then a click
  on the map) is for what the routes do not give a post: a place nearer
  than the next hut, like a farm on the way, or one further on. A click
  within 150 m of a place of ours means that place; elsewhere it means the
  spot on the route there, and the sign is told what to say. The sign
  points the shortest way there over the routes, worked out each time, and
  says which routes that is by.
- The **distance** is the metres along the route times 1.05 (what v1
  measured that one walks more than the line), under 10 km cut down to the
  half kilometre, from 10 km rounded to the whole; under half a kilometre it
  is cut down to the hundred metres and never less ("0,2 km"; v1 said 0.0).
  Written as the sign manual has it, with a comma, in the page and in the
  list for the maker.
  Where the way leads over
  a glacier or by boat it is the distance to the ice or the boat, and the
  sign says "… via Fortundalsbreen (til brekanten)".
- The **arrow** is read by someone standing at the junction and looking at
  the post: the stretch leaves to the left or to the right. A sign has its
  arrow at one of its two ends, so there is none that points straight
  ahead: one whose way leaves nearly straight on past the post points to
  the side it leans to. A post is assumed to stand 4 m from the
  junction in the widest opening between the paths. Drag it on the map to
  where it stands and the arrows follow, while it is held: the signs in the
  panel and a line over the map say which way each would point from there
  (`POST /api/v1/signs/posts/{key}/arrows`). On the other side of the path
  they turn.
- A post is **verified** when a person says that somebody has looked at
  where it stands and that its arrows are right from there. Until then its
  arrows have a question mark, in the panel, on the map (the post is dashed)
  and on the field sheet, which asks for it with boxes to tick. Placing a
  post does not verify it, and moving one that was verified undoes it. An
  arrow said by hand is not in doubt. It stops nothing: an order says how
  many of its arrows are not verified. (December 2026: held against 122
  arrows that hang in Rondane and Breheimen, 59 of those worked out from an
  assumed post were right. The other way round is as likely.) The list can
  show the sites that are verified, or those that are not. The posts of a
  trail network's signs are the same.
- A post that a person has placed **remembers** which way its signs point.
  An arrow is worked out from the routes each time, so a route that is
  mended (a stretch laid on a path, a junction moved) can turn one. The
  sign then says that its arrow has turned and which way it pointed, the
  site is marked in the list, and the route editor says so when a change
  there did it (`GET /api/v1/signs/turned`). Moving the post remembers
  anew, and so does "The arrows are right as they are"; an arrow said by
  hand is the person's own and has not turned. For posts placed before
  this was kept: `stiflyt2 signs remember-arrows`.

On a post the signs are listed as the sign manual says they hang: the name
sign on top, the signs that point right together and those that point left
together, and of signs that point the same way the longest distance on top,
the shortest at the bottom. The list for the maker and the field sheet have
them in that order too. The posts of a site are numbered, in the panel and
on the map; pointing at a sign lights up the way it points on the map, and
pointing at that line lights up its signs. Where a place has several posts,
"Take out the N that hang elsewhere too" takes out of one post what hangs
on another post of the place as well.

The **field sheet** ("Field sheet" on a site, "Field sheets" on an order)
is a page to print or to save as PDF, one sheet per site, in Norwegian: a
map with the routes and the numbered posts, the text for the back, and for
each post a table of what hangs there, with a box to tick. Of one site, or
of the sites an order has signs at (`GET /api/v1/signs/sheet?area=&site=`
or `&order=`; `ops/sheet.py`).

The list of sites has a field to find a site by name, code, route or what
it lies by, and an open site has buttons for the one before and the next in
the list as it is shown.

In the page a sign is drawn as it hangs. A wood sign (trehvit), as in the
mountains: a plank of weathered wood with the red T in its ring at the end
the arrow is at, a small black arrow, the distance and the name in italics.
A green sign as the sign manual has it: arrow, distance, name, and the
walker at the far end. A sign that points right is the same turned round.

**Decided by a person, and kept** (`ops.*`): that a site is to have no signs
("No signs here": nothing of it is ordered); its name, the
text on the back (the name and the UTM position to 10 m unless said
otherwise) and who the signs are sent to; where a post stands, or that it is
taken out; for a sign another arrow, text, distance or colour (trehvit,
grønn), which post it hangs on, or that it is taken out. What is said by
hand stands when the routes change, and is found again by the junction, the
stretch and the destination, by the routes' own ids. Every decision is in
`ops.event` with who made it.

**An order** is the signs a person has chosen to have made. Most signs hang
where they are to hang already, so an order is seldom a whole site: it is
the worn sign here and the two there that say something that is no longer
so. In the page: click the signs, at one site and the next (a click chooses
a sign, "Change" under it is for saying something else of it), then "Add
to the order". The order is the basket at the top right of the map, with
how many signs are in it: a click opens it, where a sign can be taken off
it again, and "Take out the order" gives the list
for whoever makes the signs, with v1's columns: Antall, Tekst på skiltet,
Km, Pilretning, Baksidetekst, Skiltfarge, Ruter, Sendes til. "Choose all
its signs" is for a site that is new. An order is kept as it was taken
out: what a sign said then stays, and a sign that says something else now
is marked. A sign that has been ordered is waiting until a person says "it
is up" (under the sign, or "They are up" for the signs chosen); "Ordered,
not up" in the list shows what is waiting. A sign site has no state of its own: it is its signs that hang, are
ordered and are put up. It gets its code, like BRE-SS-0001, the first time
a sign of it is ordered. On the map a site is orange with something on the
order, green with signs ordered and not up, and grey with no signs.

The base map is the same in both pages and chosen with the layers button at
the top right of the map: Kartverket's grey or colour map, or OpenStreetMap
(to look at; nothing is traced from it). What is chosen is remembered, and
is what the other page opens with (`static/basemap.js`, shared by the two
pages).

Roles: a `reader` looks; `operations` decides about signs and cannot change
routes; an `editor`, the route responsible, does both
(`stiflyt2 access add … --role operations`).

**What is decided stays with its sign while the routes are mended**
([ADR-004](../architecture/ADR-004-how-operations-hangs-on-the-routes.md)).
A decision is kept under the junction, the stretch and the place it was made
about, and read through what stands for those now: the junction it was joined
to, the part of a divided stretch that leaves the sign's junction, the place
a route end has become, the route that had the code. What still finds no
sign is **adrift**: the routes no longer give a sign from there to there. The
signs list says how many there are; each says what it said, where it was and
why, and a person says which sign it is about now or that it can be forgotten
(`GET /api/v1/signs/adrift`, `POST …/adrift/{id}/move` and `/forget`). If the
routes change back, it finds its sign again by itself.

**Others at work.** The signs are asked for as they are now when one goes in
among them and when a sign site is opened, as a route is when it is opened:
what somebody else has decided since the area was chosen shows then. Two who
decide about the same sign at once are not stopped: the later stands, for the
arrow, the text and the rest each by itself.

**Undo.** "Undo: …" at the foot of the side, and Ctrl/⌘+Z, take back your own
latest decision about signs, made in the page: a sign changed, a post moved,
forty signs put on the order in one go. What others have decided since stays;
where that is about the same sign, nothing is done. An order that has been
taken out stands (`GET` and `POST /api/v1/signs/undo`, `ops/undo.py`).

**Save or discard.** As with the routes, what you have decided about signs
since you last saved is an item of work, usually one sign site. A yellow box
above "Undo" counts it ("2 changes not saved"), with **Save** (it stays) and
**Discard** (all of it is taken back in one go). Leaving a sign site with
decisions not saved asks which: save and go on, discard and go on, "same job:
keep going" (the next site belongs to the same piece of work), or stay.
Taking out an order saves: what has gone to whoever makes the signs is not
discarded. A decision made with no sign site open and nothing else waiting is
saved as it is made. Every decision is kept the moment it is made, for
others too; where you last saved is kept on the server (`ops.saved`;
`GET /api/v1/signs/work`, `POST /api/v1/signs/work/save` and `…/discard`).

An assistant has the same (`signs`, `sign_site`, `sign_post`, `sign`,
`new_sign_site`, `add_sign_destination`, `order_signs`, `signs_adrift`,
`settle_adrift`, `undo_signs`), dry unless told otherwise; the operations
role is enough for them.

Not there yet, of what v1 has: the field sheet as PDF, and photos. See
`docs/TODO.md`.
