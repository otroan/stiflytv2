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
with the feature.

## The signs that hang there

In the mountains what a sign says is worked out from the routes ([signs](signs.md)). Near a town it is chosen by whoever
looks after the wood: held against Lillomarka's real signs (December 2026), the best rule tried gave 70 % of the places
on them, and half of what it gave hangs nowhere. So the signs are taken as they are, from DNT Oslo's own sign database
(`stiflyt2/ops/hungsigns.py`, `ops.hung_sign`), by its numbers. It is a copy, overwritten by each reading; one that is no
longer there is kept, with since when.

    stiflyt2 networks signs skilt.csv

The file is the database's export to Excel, saved as CSV. **Leave out the columns with who changed a sign and what was
noted**: they are people's names, addresses and words, are not read, and are not to lie on a server.

Signs within 15 m of each other hang at one place; a place within 60 m of a junction is the junction's. The page shows
each as it hangs, and what is odd:

- **Distances that do not agree with the trails.** A sign says a word, not where that is. It is found from the signs
  themselves: the junction or end that their distances agree on best (0.4 km at the median, most within 0.6), by the
  name where the map has it. At least three other places must have the word, four where the map has it not. Each sign is
  held against the others only, and told when it is 0.7 km and a quarter off.
- **Places the next sign does not have**: on the shortest way there, the next junction with signs has no such word.
- **Signs far from every trail**: more than 50 m, inside the boundary.
- **To be renewed, ordered or taken down**, as the database says.
- **Written in more than one way**: words so alike that they may be one place.

None of these is sure to be wrong: a sign may mean a longer way, or the trail may be missing in Turrutebasen.

`GET /api/v1/networks/{id}/signs` gives the places, their signs and the checks.

## The places the signs point to

One list for each network (`stiflyt2/ops/signplaces.py`, `ops.sign_place`): a place has one name, one position, the words
signs have for it now ("Rødtvet", "Rødtvedt (T-bane)"), and may be a **main** one, signed from further off. Words that
are no place to come to (Rundtur) are said to be none, and are left out of the checks. A word is of one place only.

A person keeps it; what the signs suggest is a draft. Words that are alike are put together, and placed where the
distances on the signs agree, or where the map has the name. Each suggestion says how many of the distances agree with
its position. Those where the map and most of the distances agree can be kept in one go; the rest are looked at one by
one. A place on the list is where it is said to be, and every sign is held against that.

One with the feature `networks` looks. To keep and change the list is a feature of its own, `network-signs`: one who
looks after a town's trails may be given it without the mountains' signs or routes. Over the
API: `places` and `suggested` of `GET …/signs`, and `PUT`, `DELETE` and `POST …/suggested` under
`/api/v1/networks/{id}/sign-places`.

## What comes next

This is to take the sign database's place. Then a person chooses where signs hang, and which of the
places on the list each points to; a rule only suggests. What becomes of a sign from
it is marked to be made until it is up (the order, the list for the maker, its state) is one code with the mountains'
signs, and takes up to three lines on a sign (`stiflyt2/ops/signs/made.py`). The database's areas (Lillomarka, Nordmarka S-O) are ready
beats, each with those who may change it. Its photos of each place are not in the export. Not before those who use it
have looked at this.
