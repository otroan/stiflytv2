# GPX tracks

Tracks walked on the routes: cleaned, laid on, and checked against the height model. Part of the reference to Stiflyt v2; the overview is the [README](../../README.md).

## GPX tracks: a feature of its own

Tracks walked on the routes, as a phone or a watch logged them, for those
who are signed in and have the feature `tracks`; adding and changing them
needs the editor or operations role as well. On the front page they are a
lens of their own under Routes ("Tracks"): the area's tracks as pink lines on
the map, a list of them (when each was walked, how long it took, who added
it), and a place to drop GPX files or choose them, many at once. A track is
of the area of the route nearest its middle, and is listed in every area
whose routes it comes within 100 m of.

A track opened says when it was walked, its length, the time in all and the
time walking, the climb by the device's own heights, and what cleaning took
out; the track as it came is a dashed line under it, and the stops are white
points. "Cut out a part" takes two clicks on the track, where a detour or the
drive home begins and ends; each part cut out is listed, with "Put it back".
"Rename", the file as it came, the track cleaned as GPX, and "Take it away".
Every change can be undone (Undo, or Ctrl+Z), as among the issues.

In the route editor the area's tracks are pink lines under your routes.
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
