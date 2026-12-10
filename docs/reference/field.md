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
- The open issues (amber, a notice to walkers red) and the photos (small and
  blue) of the areas on the map, from zoom 9 and 11. Where there are open
  issues within 2 km, the foot says how many: tap it for them, nearest first,
  each with how far and which way ("350 m northeast").

Tap something on the map to open it:

- **A route** (asked which, where several run on the line): its length, climb
  and time, its grading, who maintains it, its open issues and notices, when
  it was last inspected and had a work party (due or not), its description,
  and the photos taken along it. **To a navigation app (GPX)** hands the route
  as a GPX file to the phone's share sheet: a navigation app that takes GPX,
  Files, mail (where a file cannot be shared, it is downloaded). It works
  without a connection for a route opened before, or taken along with its
  area. **Open it in the full pages** goes to the route on the front page.
- **An issue**: what it is, what is said, who reported it and when, its photos,
  its route, and where it is on the map. **Done: it is put right** marks it
  done where you stand: what was done if you like, and a photo of it. It waits
  in the outbox as all else; sent, the issue is done, "Done 10 Dec: …" is added
  to what it says (as it says it then, so that nothing said meanwhile is
  lost), and the photo is the issue's. Notices to walkers are ended on the
  pages, not from here.
- **A photo**: the photo, when it was taken and by whom, and its issue.

Each part is there for one who has its feature (`issues`, `photos`,
`reports`), as on the pages.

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
map you have looked at (the latest 15,000 tiles), and the photos you have
opened. Before a trip, take the area's map along under **⋯**, **The map to
take along**: every tile of the coarser levels over the area, and the finer
ones within a kilometre of its routes, with its routes and places of both
seasons, all that is said of each route, its issues, when the routes were seen
to, and its photos, small. An area is 70 to 450 MB, said beside it before it
is taken: do it on Wi-Fi. **Bring up to date** fetches it again; **Let go** takes it off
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
  its tiles as `[z, x, y]` and about how much they weigh (`?brief=true`: how
  much, without the tiles). Worked out stretch by stretch, at most once an
  hour. Feature `field`.
- `stiflyt2 basemap fetch <area>`: fetch an area's map ahead, so that the first
  phone to take it along need not wait for Kartverket.

The feature is in no role when it comes: `stiflyt2 access give <email> field`
gives it to a person, `stiflyt2 access role editor --features …,field` to a role.
