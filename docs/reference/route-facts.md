# What a route is like

Descriptions, height, a route in facts, and the checks against the mapped paths. Part of the reference to Stiflyt v2; the overview is the [README](../../README.md).

## What a route is like, in words

A route can carry a description: where it goes when nothing on the ground
shows it, what it asks of the one who walks it. It is written in the same
form as the name ("Change name, code, grading…"),
shown under the name, and handed on in the export for UT.no.

## The description UT.no has

UT.no shows each route on a page of its own, with a description for each
direction. "Fetch the description from UT.no", in a route's panel, reads
that page and shows what it says: the route's code and name there, the
places at its ends, length, grading, and the two descriptions as one text,
each under the way it is walked. Nothing is changed until you choose "Take
it as the description"; the text can be changed first, and Undo brings the
old description back.

Which page is the route's cannot be looked up: UT.no has no search that is
open to a program (its API wants a client that UT.no issues). So the first
time, find the route on UT.no and paste the address of its page. The number
in it is kept with the route (`core.route.utno_id`, handed on in the export),
and the route's panel links to the page. If UT.no has the route under
another code than yours, you are told so before you take anything.

One page is read when a person asks, never faster than one a second, and
nothing goes through routes on its own. An assistant has the same as the
tool `on_utno`. Descriptions on UT.no are DNT's, licensed CC BY-NC.

## How high a route goes

A route says what it climbs: metres up and metres down, walked from its
first end to its last (the other way the two change places), and the lowest
and highest point. The panel draws the profile, with snow and ice shaded
and the places it passes ticked off; pointing at the profile shows the spot
on the map, and a click goes there.

The heights are Kartverket's: its height service
(`ws.geonorge.no/hoydedata/v1/punkt`) answers how high the ground is at a
point and what kind of ground it is, from the 1 m terrain model. Each
stretch is asked about at its own corners and in between, no further apart
than 10 m, and the answers are kept by the checksum of its line
(`height.profile`): asked once, shared by every route on the stretch, and
asked again only when the line is moved. A stretch put back as it was finds
its heights again.

    .venv/bin/stiflyt2 height           # how much has heights
    .venv/bin/stiflyt2 height fill      # ask about everything that has none (jot: one area)

The nightly check does the same for what was moved during the day, and
opening a route asks at once for what it lacks, as far as a short wait
allows. What a route climbs is handed on (`ascent_m`, `descent_m`,
`lowest_m`, `highest_m` in the export) only when it is known for all of it.

A rise counts from where the line turns upward, and only once it is 2 m or
more (`height.COUNTS_M`): the terrain model is exact to the decimetre and a
line on the map is not, so across a slope it wanders a little up and down,
and every such step would otherwise be counted as climbing. On the routes
of Jotunheimen that takes 2 to 10 % off the plain sum. Water is not walked
and has no part in it.

For each way a route also says how long it takes and what grading its
numbers give. The time is Naismith's rule, as v1 had it: 4.8 km an hour and
six minutes more for every 100 m climbed, for a fit walker on a path with no
rests; and Langmuir's addition for going down steeply: ten minutes more for
every 300 m lost on ground steeper than 12 degrees (21 %, taken over 50 m).
The grading is what length and climb alone make of it by the marking
handbook, walked one way: green under 5 km and 300 m, blue under 10 km and
600 m, red under 20 km and 1,000 m, black beyond. What is lost on that
steep ground counts half of what is climbed, as the handbook says of very
steep terrain; where "very steep" begins it does not say, and 12 degrees is
our reading.

**Where nobody has set a grading, the one its numbers give stands in**: the
harder of the two ways. It is shown as the route's grading, with the words
that it is by length and climb, and handed on in the export (`grading`, with
`grading_from` saying `set` or `length and climb`). It is worked out each
time, so it follows the line when the line is changed, and it is never
written into the route: a grading set by a person, or taken over from
Turrutebasen, is what stands. Kartverket is asked for it too (decided 2026-11-17), once a person has said the route is done, like the name: for a
line nobody has checked it is a guess. "Not graded" (I) counts as nobody
having set one. The ground underfoot and how exposed a route is are the rest of a
grading and are not known here, so the numbers can come out too easy and
never too hard. On 2026-11-17, of 120 routes 3 had a grading set; by the
numbers 52 are black, 47 red, 12 blue and 6 green, and the two that are set
(bre29 black, jot50 red) come out the same.

Time and gradings are in the panel, in the export (`minutes`,
`minutes_back`, `grading_at_least`, `grading_back_at_least`) and in what an
assistant gets. None is given for a route whose heights are known only in
part.

## A route in facts, to write a description from

`GET /api/v1/owned/routes/{id}/facts`, and the tool `route_facts` for an
assistant, give a route as it is walked (`domain/factsheet.py`):

- **Sections**, cut where something changes: at a place, where another
  route joins, leaves or meets it, where path becomes road or glacier, where
  the marking stops. Each with its length, what it climbs, minutes each way,
  the ground under it as Kartverket's height service has it (open, forest,
  bog, snow and ice, lake, river) and its steepest 200 m. A few metres
  between two junctions, or between two arrival points of one place, are
  folded into the section beside them.
- **Points** in order: places, junctions and which routes they are with,
  water under the line with the bridge or ford where one is known, the info
  points of Turrutebasen, the highest and lowest point.
- **Steep parts**: 20 % or more over 200 m or more, and which way they go.
- **Names** from Stedsnavn within 200 m (lakes, valleys, glaciers and
  mountains within 600 m: their names lie in the middle of them), with how
  far along, how far off and on which side as it is walked.
- **What it cannot tell** (`not_known`): what the path is like underfoot,
  exposure, most stream crossings and bridges, the seasons.
- **What «Til fots i Norge» said** (`in_the_book`), where it is kept: the
  edition, the page, the route's number and heading in it, the time and the
  text, read from a scan of the 2005 edition. It may be misread or out of
  date; an assistant may draw on it, saying so. It is kept beside the route's
  own description, never in it (`core.source_reference`, a claim of the
  source `til_fots_i_norge`), and shown folded under the description on the
  front page. 583 routes have it, those whose number and end places fit the
  book's (2026-12-14). Where more editions are kept, `in_the_books` is what
  each said, the earliest first, and with the feature `books` an assistant
  reads the page whole with `book_page` ([the guidebooks](books.md)).

It is meant for drafts: an assistant writes a description from it in
Norwegian, asks the person about what the data does not say, and sets it
(`describe_route`) only when the person has read it. Bridges are the thin
part. The paths we load carry no mark for a bridge; what is known is a named
bridge, footbridge or ford in Stedsnavn (11,211, 131 and 1,015 in all of
Norway, 10 of them beside our routes) and a bridge among Turrutebasen's info
points (304 in all, 2 beside our routes). See `docs/TODO.md`.

## A route against the mapped paths

The panel of a route of yours says how much of it has a mapped path or road
beside it (within 25 m), and what laying it on them would give: its length
then, against its length now and in Turrutebasen, how many stretches change
and by how much at most. "Show it on the map" draws the line it would be;
"Lay it on them" does it, as one action that Undo takes back.

Laid, two stretches may leave a junction by the same line: the junction lay
a little off where the paths part, and they now run together on one path
into it, crossing each other without a junction (ron83 and ron32 for 51 m).
Laying moves such a junction along to where they part, as dragging it there
would (see the route editor), and says how many it moved. An arrival point of
a place, a junction where a route ends, and one where more than two
stretches leave together or run together further than 500 m stay where
they are, for the person to look at.

The line is looked at every 10 m. Where a mapped line runs beside it for
120 m or more, and is about as long as the line itself there, the route
takes the mapped line. Where nothing is mapped beside it, or a path only
crosses it, the line stays as it is. This is for a route that follows a
mapped path in the valley and cairns over the top.

Between two parts that run beside a mapped line so, the line is often the
same path drawn with fewer corners: a zig-zag up a slope drawn as three
straights, a shore cut straight. There the route takes the mapped way
between the two parts as well, where that way is about as long as the line
is there (0.6 to 1.5 times) and nowhere lies more than 250 m from it. So
also from a part that runs beside a mapped line to the end of the stretch,
where the junction there lies by a mapped line itself. A stretch that runs
beside a mapped line nowhere is left as it is: "Lay all of it on the path
between its ends" is for that, stretch by stretch. The
panel says how much of the route that is, and the line it would be is drawn
before anything is laid: look at those parts, since a route that leaves the
path on purpose and comes back to it, by a way about as long, is taken for
the same. A mapped way that goes round (a path higher up the slope, much
longer or further off) is not taken, and the line stays as it is there.

Fixing the line itself,
a click on a stretch offers the same for that stretch alone, beside "Lay all
of it on the path between its ends", which replaces the whole line with the
mapped way between its two ends. Laid once, a route stays as it is when laid
again.

"Against the mapped paths" in the area section compares every route of the
area at once (half a minute for Jotunheimen) and lists those that would
change, each with its share and its length before and after. A route is laid
from the list, or all that are not done in one action. All in one action
move no line further than where a mapped line runs beside it (25 m): what
lies further off, between two such parts, is left, and a route that has such
parts says how much in the list and is laid by itself, where its line is
shown first. Stretches that a route you have said is done runs over are then
left alone.

## Proposed repairs

The area section lists repairs simple enough to approve at a glance, under
"Proposed repairs": a short extra end to take out (up to 100 m), two pieces
lying close to join on foot (up to 150 m), a few metres that begin and end at
the same junction, a route that ends one stretch short of where a place's
routes meet to carry on along that stretch, a route end at no place to make
a place of where something there has a name, and a stretch Turrutebasen says
follows a road or track to lay on the mapped line (when it moves 3 to 60 m).

An end is named after a hut within 300 m; else after a hotel, a summit, a
summer farm, a farm, a cabin, an old site or a bridge in Stedsnavn near it
(60 to 200 m by kind); else after the road it ends on, with the nearest named
thing added ("Sognefjellsvegen ved Dumma") where the road is long or the name
is taken. Where the name belongs to a place already and the end is within
150 m, the proposal is one more arrival point for that place. An end with
nothing named near it is left for a person to name. Each is tried out first, in
a transaction that is rolled back, and offered only if the route comes out as
one line. Click one to see it; approve it, approve a whole group, or open the
route and do it your own way. A candidate that is not yours yet is made yours
by the approval. An approved repair does not make the route done.

A finding about the network that is right as it is (an isolated route, a
dead end at a summit) can be said to be so: click it, "This is right as it
is". It moves to a list of its own and can be brought back.

## Descriptions from UT.no, many at once

On 2026-12-29 the descriptions of some 390 routes that had none were taken from UT.no (`stiflyt2 utno read` and `utno
take`, module `domain/utnotexts.py`). UT.no's map loads a file of its routes for everybody, whose lines say the numbers
of the routes' pages; each page was read once. A text was taken where the page's line is the route's (nine tenths of each
along the other), turned as the route is walked here. UT.no goes by from and to and shows no route number; a code that
lies behind a page is not kept up there, and settles nothing. Such a route says "Taken from UT.no", with the way to its page, until its text is written anew. Without
`--really` the command only says what it would do, and which pages are for a person to look at.
