# Discontinued, not published, withdrawn, a sketch, manual

A route that is kept for its history, kept and not shown, or no route of ours. Part of the reference to Stiflyt v2; the overview is the [README](../../README.md).

## A route that is discontinued

A route given up in the terrain (rockfall, a bridge gone) can be wanted here
all the same, for its history. Withdrawing it would say it never was a route
of yours. "It is discontinued" at the bottom of a route's panel says since
when and why; "In use after all" takes it back. A discontinued route stays a
route of yours with its line, stretches and history. In the route editor it
is drawn grey and dotted, stands as "Discontinued" in the area's list (with a
maintainer chosen above the list, only where that maintainer is said to look
after it: the others are a click away), and is found by the search at the
top. On the front page it is listed apart, under the area's routes in use
("Discontinued"), is found by the search, and when opened says that it is
discontinued, since when and why; it is in none of the area's numbers, and on
the map only when it is the route open. It is left out of:

- the network checks and the to-do list;
- the planner: a stretch that only discontinued routes run over is not used
  when a route is laid out or an end is moved;
- proposals, and laying routes on the mapped paths.

It is reported for as long as it is kept here. Where Turrutebasen still has
it, Kartverket is asked to take its number off every segment, with the reason,
until an import shows that they have. In the export for UT.no it is handed on
with the others, with `state` discontinued, since when and why, and whether
Turrutebasen still has it: whoever still shows it is to take it out.
`--in-use` (`discontinued=false`) gives a file of only the routes in use,
`--discontinued` only the discontinued ones.

## A route that is kept and not published

A route can be wanted here without being for the public: kept for its
history, or not ready to be shown. "It is not to be published" at the bottom
of a route's panel asks why; "Publish it after all" takes it back. It is
another thing than discontinued: nothing is said about the terrain. A route
that is not published

- is left out of every file for UT.no;
- has nothing new asked of Kartverket on its account (no segment added for
  it, no number put on a segment), and where Turrutebasen has the route,
  Kartverket is asked to take its number off, with the reason;
- is otherwise a route like any other: in the list (with "Not published"), on
  the map, in the network checks and the to-do list, and it can be done.

## A route that is a sketch

A route laid out roughly by a script and not looked at is a sketch
(`core.route.sketch`, saying why; domain migration `d0024`). The routes of
Til fots i Norge (2005) that Turrutebasen lacks are laid out so: through the
names in the book's text, along the mapped paths as far as they lead, across
country on the planner's lattice (round water, nowhere steeper than 35
degrees) and straight where that goes far round; discontinued, with the
book's text, and a sketch.

A sketch is in none of the default views: not among an area's routes or its
discontinued ones, not on the map, not on the field page, not in the numbers.
"Show the sketches" under the area's routes lists them and draws them on the
map, brown and dashed; opened, one says "Sketch, laid out automatically" and
why. It is changed in the route editor as any route, and "Make it a route
proper" (front page or editor, `DELETE /api/v1/owned/routes/{id}/sketch`)
takes the mark away: from then on it is what it says, in use or discontinued.
On the map's tiles sketches are `sketch_ids`, apart from `ids` and `gone_ids`.

## A route on the manual list

What a script or an assistant could not settle about a route, or should not
settle without a person (the book names another hut, an end stops 4 km short
of the hut and no path leads there, a stretch is walked twice), is said on the
route itself: it is on the manual list (`core.route.manual`, saying what a
person is to look at; domain migration `d0026`). In the route editor it is a
magenta band under the route, a switch of its own in the legend ("Your route,
for a person to look at", on unless turned off), and the route's panel says
what, with "Change" and "Take it off the list"; "Put it on the manual list" is
among "Discontinued, not to be published, manual, or withdrawn…". On the front
page "Show what is for a person to look at" under an area's routes lists them
with what each is, and draws the band on the map; the choice is remembered,
and is the editor's too. A route opened there says it.

Said to be done, a route is off the list, and its history says so. An
assistant puts a route on it, or takes it off, with `manual`; over the API,
`PUT /api/v1/owned/routes/{id}/manual` (`version`, `why`) and `DELETE
…/manual?version=`. On the map's tiles the routes on it are `manual_ids`; in an
area's lines each stretch says `manual`. It is otherwise a route like any
other: in the lists, the numbers, and what is handed on.

## A route that is no route

A route always has at least one stretch. Its only stretch cannot be taken
out, and a route with none cannot be said to be done: it is withdrawn
instead ("Withdraw route" at the bottom of its panel, or in the popup of its
only stretch). In the list its Turrutebasen candidate then stands as
"Withdrawn", with what follows from it: Kartverket is asked to take the
number off where other routes of yours run over nearly all of it, or where
all of it is under 100 m (a number on a stray bit of line); otherwise it is
left as a candidate. Withdrawn saying why (`DELETE
/api/v1/owned/routes/{id}?why=…`, or the assistant's `set_state` with `why`),
its number is asked off wherever it is, with what was said: boat legs on
Femund under numbers of their own, which are part of the walking routes.
Withdrawn again without a word, the latest withdrawal says.
