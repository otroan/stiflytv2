# GPX tracks

Tracks walked on the routes: cleaned, laid on, and checked against the height model. Part of the reference to Stiflyt v2; the overview is the [README](../../README.md).

## GPX tracks: a feature of its own

Tracks walked on the routes, as a phone or a watch logged them, for those
who are signed in and have the feature `tracks`; adding and changing them
needs the editor or operations role as well. On the front page they are a
lens of their own under Routes ("Tracks"): a list of the area's tracks (when
each was walked, how long it took, who added it), and a place to drop GPX
files or choose them, many at once. On the map the area's tracks are green
lines over the routes, a layer of their own whatever part of the page is
shown: a button among the map's own switches them off and on, as the
photos' does, and the choice is remembered (and is the route editor's
too). Where no route runs, pointing at a track says which it is. A track is
of the area of the route nearest its middle, and is listed in every area
whose routes it comes within 100 m of.

A track opened says when it was walked, its length, the time in all and the
time walking, the climb by the device's own heights, and what cleaning took
out; the track as it came is a dashed line under it, and the stops are white
points. "Cut out a part" takes two clicks on the track, where a detour or the
drive home begins and ends; each part cut out is listed, with "Put it back".
"Rename", the file as it came, the track cleaned as GPX, and "Take it away".
Every change can be undone (Undo, or Ctrl+Z), as among the issues.

In the route editor the tracks are green lines under your routes, to
compare them with: those of the area chosen, or with none chosen (a route
opened from the front page) those of the area the open route is of. The
green button among the map's own switches them off and on, as on the front
page, and so does "GPX track walked here" among the layers.
With "Fix the line itself", a stretch offers "Lay it on a GPX track…": the
tracks that pass both its ends within 60 m, unbroken, each with the length
the stretch would have and how far its ends lie from the track; pointing at
one draws the line it gives, and a click lays the stretch on it. The line
becomes the track's way between the ends (cleaned, its corners kept to a
metre); the ends stay where they are, and where a track passes an end more
than once (out and back) the way nearest the stretch's length now is taken.
It is a change to the stretch like any other: every route on it follows,
Undo takes it back, and the stretch says which track it was laid on. Over
the API: `GET /api/v1/owned/stretches/{id}/tracks` and
`POST /api/v1/owned/stretches/{id}/track` with `track` and `dry_run`; an
assistant has `lay_on_track`.

A track with the device's times and heights is checked against
Kartverket's height model (the same point service and the same 10 m as the
routes' heights) and Naismith's rule, at night (`stiflyt2 tracks check`, in
the nightly refresh) or at once ("Check it now"): the climb by the device and
by the model along the same way, how far apart their heights lie, and the
time the rule gives (with Langmuir's addition for steep descents, as for the
routes) against the time walking. The Tracks lens says what the area's
checked tracks come to together: how much longer or shorter than the rule
walking took, over all of them and from the least to the most, and the
devices' climb against the model's. That is what says whether the rule, as
the routes use it, needs a factor (`GET /api/v1/tracks/compared?area=`,
`POST /api/v1/tracks/{id}/check`).

What came is kept as it came, once, by its digest: every point with its
height and time, in `ops.track_raw`, and the file on the server's disk
(`settings.tracks_dir`, `var/tracks/`), with a copy in the bucket where one
is set up ([photos](photos.md), "Where the files are": a track's file is
small and stays on the disk). Cleaning (`ops/tracks.py`) moves no
point but those of a stop and smooths nothing:

- a point that jumps away and back faster than anyone walks (6 m a second;
  with no times, one out 40 m or more and back) is taken out;
- where the device stood still for two minutes or more (within 12 m), what
  it logged there is one stop, and the stop is not counted as walking;
- the parts of a file are joined where one begins within 50 m of where the
  one before ended (a watch paused), and a track is cut in two where two
  points lie more than 300 m apart with ten minutes or more between them,
  or faster than one walks (the device was off, or in a car);
- what was cut out by hand is left out.

The track cleaned and what it comes to are in `ops.track_line`, worked out
once for each way the track has been cut, so that Undo needs no work. They
are left out of the nightly copy and made again by
`stiflyt2 tracks clean-again` (also after the cleaning has changed:
`--every`). Tracks are taken in from the command line with
`stiflyt2 tracks take-in FILES --by NAME`: GPX files, or v1's tracks as a CSV
export of its table (lines alone, with no heights or times). `stiflyt2
tracks` counts them by area.

Over the API: `GET /api/v1/tracks?area=|route=`, `GET /api/v1/tracks.geojson?area=`,
`POST /api/v1/tracks` with the file as the body and `area`, `name`,
`filename` in the query, `GET /api/v1/tracks/{id}` (with its lines, stops and
cuts), `GET /api/v1/tracks/{id}/gpx` (`?cleaned=true`), `PATCH` (`name`,
`area`) and `DELETE` on one, `POST /api/v1/tracks/{id}/cuts` with
`from_point` and `to_point`, `DELETE /api/v1/tracks/{id}/cuts/{n}`, and
`GET`/`POST /api/v1/tracks/undo`. An assistant has `route_tracks`.

## The routes against the tracks

Under the list, the Tracks lens holds the area's routes against its tracks:
the stretches that lie more than 15 m from where two tracks or more agree
that the way goes (they pass within 60 m, and lie within 12 m of each
other), for 100 m or more in one piece. Each with its routes, how much of
it lies so and how far off, and how many tracks say so; a click shows the
spot, and "Fix it" opens the route in the route editor, where the stretch
can be laid on a track or on the mapped path. A track that begins or ends
near a stretch says nothing of it there, and one track alone says nothing
at all: it is where somebody walked that day. It shows where to look, not
where the path is (`GET /api/v1/tracks/off?area=`, `tracks.off_the_tracks`;
some seconds for an area with many tracks).

## Only the tracks along the routes

A watch has logged everything its owner did, most of it nowhere near a
route. A track can be asked to be kept only where it follows one. It
*follows* the routes where it stays within 100 m of one for 300 m or more:
crossing a route, or walking beside one for a short way, is not following
it. It is kept when that comes to 500 m in all. One that does not leaves
nothing behind: no file, no points, no entry in the log of changes.

The routes that count are those of the areas with routes in use here
(`bre`, `jot`, …): the routes in use themselves, and DNT's in Turrutebasen
in the same areas, its foot routes and its ski trails (an area's winter
routes are DNT's before they are made ours). The track is asked every 25 m
along it, cleaned, which routes pass within 100 m (`tracks.followed`). A
track kept so that lies near none of the routes in use (a ski trip along a
winter route that is not ours yet) is of the area of the route it follows
furthest, by the three letters of its code.

- `stiflyt2 tracks take-in FILES --by NAME --only-along-routes` counts those
  not kept as `not_along`.
- `POST /api/v1/tracks?only_along=true` answers 201 with the track and
  `followed` (the metres along routes, and the routes, the one it follows
  furthest first), or 200 with `kept` false and how far it did go along
  them.

## From Garmin Connect

`stiflyt2 tracks from-garmin --by NAME` goes through everything a person
has at Garmin Connect and keeps the tracks along the routes, as theirs. It
is made to fetch little:

1. The list of activities is read, 200 at a time: for each, its kind, the
   day, where it began and how long it was.
2. Left out without being fetched: the kinds that are no walk and no ski
   trip (on wheels, on water, by engine or lift, in the air:
   `garmin.OTHER_WAYS`); those with no position (done indoors); and those
   that began further from every route than they are long, with 500 m to
   spare. One that began further off cannot have reached a route.
3. The rest are fetched as GPX, a second apart, and kept only where they
   follow a route, as above. A track's name is the activity's, and its
   `origin` is `garmin:` and the activity's number.
4. What has been looked at is written in the person's ledger (the
   activity's number, day and kind, and what came of it: no positions, no
   names), so that the next run fetches what is new and nothing twice.

As it goes it says how far it has come: what the list came to, and a line
for each activity fetched, numbered out of how many there are, with the day,
the kind and what came of it (`--quiet`: nothing but the counts at the end).

`--dry-run` goes through the list and says how many would be fetched,
fetching and keeping nothing. `--also tnm,dov` lets DNT's routes of further
areas count, `--since 2020-01-01` leaves out what is older, `--again` begins
the ledger anew (what is kept already is still not fetched), and `--list`
names each track kept. Otherwise it prints counts: how many were listed,
left out as of another kind, with no position or too far off, fetched, kept
and not kept; the kinds left out; and `elsewhere`, how many of those too
far off began within reach of DNT's coded routes of other areas, by area,
which is what `--also` would bring. Where Garmin says it is asked too much,
the run stops and the rest is fetched the next time.

The person signs in first, once, at a terminal on the server:
`stiflyt2 tracks garmin-sign-in --by NAME` asks for the e-mail address, the
password and the one-time code where Garmin wants one. The password is not
kept. What Garmin gives in return is kept in a directory for each person
under `var/garmin/` (`settings.garmin_dir`), which only the service's user
can read and which is in no copy and no bucket: it is as good as the
password for as long as Garmin takes it. Removing the directory forgets it
here; Garmin's own account settings are where it is revoked.

Garmin offers no way in for a person's own programs. This goes the way its
phone app goes, through the library `garminconnect`, which is not installed
with the rest (`pip install 'stiflyt2[garmin]'`), only reads (the list, and
the track of an activity), and may stop working the day Garmin changes
something there. Tracks saved from Garmin Connect one by one as GPX are
taken in with `tracks take-in --only-along-routes` instead. (The export of
a whole account that Garmin sends on request holds the watch's own files,
FIT, which are not read here.)

## How old

Nothing is deleted for its age (decided 2026-12-23). Above the tracks of an area, and so on the map, one chooses to
see all of them, or those walked in the last 5, 3 or 1 years (by when they were walked, else when they were added);
the choice is one's own, kept in the browser, and holds for the photos too.
