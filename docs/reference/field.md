# Stiflyt on the phone (`/felt`)

The field page is Stiflyt for a phone, out on the routes, also where there is
no connection. Why it is a page and not an app: ADR-009.

## Putting it on the phone

Open `/felt` on the phone, signed in (the link **On the phone** at the foot of
the front page, for those with the feature). Then:

- **iPhone**: in Safari, tap Share, then **Add to Home Screen**. It opens as an
  app from there, signed in on its own: sign in once in it.
- **Android**: Chrome offers to install it, or **Put Stiflyt on the home
  screen** under the page's **⋯**.

Open it once with a connection. After that it opens without one.

## What it shows

- The map (Kartverket's, kept on the server), the routes of ours of the
  season (the sun and the snowflake at the top), and the places.
- Where you stand, followed as you walk (the arrow at the right).
- At the foot, which route you are on ("On jot48 Gjendebu – Leirvassbu ·
  ±8 m"), or how far it is to the nearest, within 150 m.

## What you can do there

- **Report an issue here**: an issue on a route within 150 m (the nearest
  first), at the spot of the route nearest to you. What it is about (clearing,
  marking, sign or post, bridge, wet ground, other), what is wrong, and a
  photo if you like. Notices to walkers (closed, warning) are put up on the
  pages, not from here.
- **Take a photo here**: a photo kept where you stand, with what it shows if
  you like.

Both need the editor or the operations role and the features `issues` and
`photos`, as on the pages.

## Without a connection

What you report is kept on the phone and sent when there is a connection: at
once when there is one, when the page is opened again, and every minute while
it is open. The arrow at the top (↑ 2) says how many wait; tap it to see them,
send them now, or throw one away. One the service refuses waits with what it
said, for you to try again or throw away. Signed out, they wait until you
have signed in.

The page and the routes are kept on the phone as you use it, and so is the
map you have looked at (the latest 15,000 tiles). Before a trip, take the
area's map along under **⋯**, **The map to take along**: every tile of the
coarser levels over the area, and the finer ones within a kilometre of its
routes, with its routes and places of both seasons. An area is 50 to 300 MB:
do it on Wi-Fi. **Bring up to date** fetches it again; **Let go** takes it off
the phone.

The phone may clear what a page keeps when it runs short of room. On the home
screen the page asks to have it kept; under **⋯** it says whether the phone
has said yes.

## On the server

- `GET /felt`: the page. `GET /felt.webmanifest`, `GET /felt-sw.js` and the
  icons are reached without signing in: a phone asks for some of them without
  its cookies.
- `GET /api/v1/basemap/topo/{z}/{x}/{y}.png`: a tile of Kartverket's
  topographic map, fetched from Kartverket the first time and kept in
  `var/basemap` (`STIFLYT2_BASEMAP_DIR`), fetched again after 60 days.
  DNT's agreement with Kartverket lets it keep the map. Feature `field`.
- `GET /api/v1/basemap/areas/{area}`: an area's map for a phone to take along,
  its tiles as `[z, x, y]` and about how much they weigh. Feature `field`.
- `stiflyt2 basemap fetch <area>`: fetch an area's map ahead, so that the first
  phone to take it along need not wait for Kartverket.

The feature is in no role when it comes: `stiflyt2 access give <email> field`
gives it to a person, `stiflyt2 access role editor --features …,field` to a role.
