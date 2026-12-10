# ADR-009: Stiflyt on the phone, as a page that works offline

Status: first step built 2026-12-10 (`src/stiflyt2/field.py`, `basemap.py`,
`api/field.py`, `static/felt/`). Not yet tried on a phone in the field.

## The problem

The work on the routes is done out on them: a tree across the path, a sign
gone, a wet stretch, a photo of it. The pages are made for a computer, ask the
service for everything, and show nothing where there is no connection, which
is most of the mountains. v1 had a page for the phone that followed one's
position; v2 had none.

The route responsible asked whether an app of its own for the iPhone was
realistic.

## Decision

1. **A page for the phone first, not an app from the App Store.** `/felt` is a
   page of its own, made for a phone held in one hand, that can be put on the
   home screen and opens as an app (a web app manifest). One set of code, the
   same sign-in and service as the pages, every kind of phone, nothing to be
   approved by Apple or Google, and nothing to install but the page.
2. **It works without a connection.** A service worker keeps the page, what
   the service last said (the routes, the places, who one is), and the map that
   has been looked at. What a person says (an issue at the spot, a photo) is
   kept on the phone in an outbox and sent when the network is back, in the
   order it was made. An issue already sent is not sent again when only its
   photo is left.
3. **Only issues and photos are said from it**, and an issue marked done.
   Nothing of the routes is
   changed from the phone: that is the route editor's, with its saving and
   its undo, and changes made offline to shared stretches would meet other
   people's.
4. **The map is kept on the server and taken along by area.** DNT has an
   agreement with Kartverket that lets it keep Kartverket's map, also the
   levels from zoom 12 in, which hold data of the Geovekst cooperation.
   The server fetches each tile once and hands it to the phones; an area's
   map (every tile of the levels to 12 over its routes and 5 km round,
   and those within 1 km of a route at 13 to 15) is taken along before a
   trip, on Wi-Fi.
5. **It is a feature, `field`**, as every part is (ADR-005): the page and the
   map are for those who have it. What it sends asks for the features
   `issues` and `photos`, with the role they ask for anyway.

## What a page on an iPhone cannot do

These are the reasons an app of its own might still be made:

- It cannot follow the position with the screen locked, so a track cannot be
  logged in the pocket.
- What it keeps may be cleared by the phone when room runs short. It asks to
  have it kept, and is more likely to be granted that from the home screen.
- It sends nothing while it is closed: what waits is sent when the page is
  opened with a connection.

If those come to matter in the field, the same page can be wrapped as an app
(Capacitor or the like) with native position and storage, before anything is
written anew. That needs an Apple developer account and TestFlight.

## Not decided

- Reports (an inspection, a work party) from the phone, and signs looked at
  on the spot: the next things to bring to it. A route's details, the photos,
  the open issues near one, an issue marked done on the spot, and a route as
  GPX for a navigation app came first (2026-12-10).
- Smaller map packages: Kartverket's tiles weigh 45 to 125 kB as PNG, so an
  area is 70 to 450 MB. Made WebP on the server they would likely be a third
  or a quarter of that.
- How long the server keeps the map before it is fetched again (60 days now).
