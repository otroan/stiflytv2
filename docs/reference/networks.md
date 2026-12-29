# The trail networks near the towns

The marked trails of a wood near a town, put together from junction to junction (the feature `networks`, module
`stiflyt2/ops/networks.py`, the page `/nett`). Part of the reference to Stiflyt v2; the overview is the
[README](../../README.md).

## Why

People walk criss-cross in the woods round a town, from junction to junction and not from A to B. Made into routes,
their trails would be hundreds of numbers nobody asks for. So such a trail is in a **network**, and only the few real
routes there, as the guidebook numbers them, are routes, on top of it.

- A **network** is a name (Lillomarka), the association that looks after it, and a boundary. It has no number.
- A **junction** is where three or more trails meet; an **end** is where one starts or stops.
- A **stretch** is the trail between two of them, known by its ends: Jensrud – Sinober.

## What is in one

Every segment of Turrutebasen whose middle is inside the boundary and that an association of DNT's looks after, alone
or with others (as [the trails without a number](unnumbered.md) are told to be DNT's). Nobody picks them out. The lines
stay Turrutebasen's: nothing of them is kept here, and they are worked out anew when it has changed.

Turrutebasen divides a trail wherever something was reported or a road is crossed. They are put together so:

- Ends within 3 m of each other meet; an end within 3 m of a line, or two lines that cross, make a junction there.
- Two lines between the same ends, no more than 8 m apart at the middle, are one trail reported twice.
- Junctions with no more than 20 m between them are one: the crossing of a road.
- What is then between two junctions or ends is a stretch, with the route numbers and associations of all its pieces.
- A few metres by themselves (20 or less) are left out. A longer trail joined to nothing else is listed as such.

A junction is called by the nearest name within 800 m: a DNT hut's or a place of ours first, then the map's (a farm, a
lake, a hill). A name goes to the one junction nearest it; the others by it are "near" it. Nobody has checked them.

**A stretch and a junction have no id that holds** from one delivery of Turrutebasen to the next. Before anything is
kept about one (its state, an issue, a sign), that has to be found out.

## Making one

From the command line so far: the boundary is a GeoJSON file with one polygon, and drawn anew with the same name.

    stiflyt2 networks keep Lillomarka lillomarka.geojson --association "DNT Oslo og omegn"

## Over the API

`GET /api/v1/networks` lists them, `GET /api/v1/networks/{id}` gives one with its stretches and junctions; both for one
with the feature. Nothing can be changed there.

## What comes next

Beats (5–15 km, each with whoever marks it), issues and a map to print; then the places signs point to, and signs. Not
before somebody who marks the trails has looked at this.
