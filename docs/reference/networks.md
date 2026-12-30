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

**The export leaves lines out.** The sign database exports a line only where it was given a number, so a sign may have
more on it than the export says: of 6,420, 165 came with no text at all (December 2026). They are said to have no text
in the export. A copy of the database itself would have them.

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

## The signs a person says

Near a town a person says where signs stand and what they point to (`stiflyt2/ops/netsigns.py`, `ops.net_site`,
`ops.net_sign`). What follows from that is worked out each time, so that it is right when a trail, a place or its name
is changed.

- A **place for signs** is at a junction (a click within 40 m of one means it) or on a trail (within 60 m). It has a
  name, which is on the back of its signs unless something else is said, and a post: where it stands is
  assumed until a person says: from the arrows that hang there, which tell from which side they are read; with none, as
  in the mountains, in the widest opening. (Without them half of Lillomarka's arrows came out the other way.)
- A **sign** has up to three lines. Each is a place on the network's list, or words of its own. How far it is to a place
  is the shortest way by the trails, 5 % added, to the tenth of a kilometre; a distance said by hand stands. Both are
  settings of the network ("How far it says it is"), as nothing is decided for all towns.
- The **arrow** is by the way to its first line and where the post stands, or said by hand. A line that is another way
  than the first is told of.
- A way out with no sign **could have** one: the nearest place that way, and up to two main ones within 8 km. It is a
  suggestion only.
- The **state** of a sign is said by a person: in order, to be renewed, to be taken down, not up yet, not known.

**Taking over from the sign database.** What hangs at one place is taken over together, by whoever is to change
something there: the signs are then ours, and the database's are not shown. A word on the list of places becomes that
place; other words stay, with the distance they had. What hangs there is kept beside what the sign is to say (`hangs`),
and it is told where they differ: other words, or a distance more than 0.3 km and a tenth off. Take the place away, and
the database's signs are shown again.

**From being marked to be made until it is up** a sign is as any other (`stiflyt2/ops/signs/made.py`): the order keeps
what it says for good, the list for the maker is `/api/v1/signs/orders/{id}.xlsx`, and once it is said to be up, what
the order said is what hangs there. An order is of the network, by its name.

Changing asks for the feature `network-signs`. Each change is saved as made, and is taken back with "Undo"; an order that
has been taken out is not. The addresses are under `/api/v1/networks/{id}`: `sites`, `sites/take-over`,
`sites/{site}/signs`, `net-signs/{sign}`, `orders` and `up`.

## What comes next

All signs of the sign database are to be taken over at once, when it is to be put away; its photos of each place are not
in the export. Its areas (Lillomarka, Nordmarka S-O) are ready beats, each with those who may change it. Not before
those who use it have tried this.
