# Stiflyt on the phone (`/felt`)

The field page is Stiflyt for a phone, out on the routes, also where there is
no connection. Why it is a page and not an app: ADR-009.

## Putting it on the phone

Open `/felt` on the phone, signed in (the link **On the phone** in the person menu, at the right end of the band of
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
- **A sign post** (green dots from zoom 12; a red ring where a sign is to be
  ordered): what each sign on the site's posts is to say, as the signs part
  works it out with what has been decided laid over (arrow, name, kilometres,
  wood or green), to hold up against what hangs there. **Report it wrong**
  (a sign) or **Something wrong with the post**: missing, damaged, the wrong
  name or distance, pointing the wrong way, or something else, with more if
  you like and a photo. It is sent as an issue of the kind "sign or post" on
  a route of the site, saying which sign ("Sign “→ Sprongdalshytta 16.0 km”
  at Arentzbu: damaged"), for operations to decide what to order.

### An inspection or a work party

With the feature `reports` and the editor or operations role, a route's sheet
offers:

- **Start an inspection here**: the phone keeps the route and where on it you
  began (the page may be closed meanwhile). The foot says "Inspection of
  bre47 since 09:12 · End it".
- **End it** (or **End the inspection** in the route's sheet): the report, of
  the part from where you began to where you stand, or of all of the route.
  Where you are not on the route then, or where you began is not known, it is
  of all of it.
- **Report an inspection or work party**: the same report at once, of all of
  the route.

The report says what it was (inspection or work party), the day, the state
found (inspection) or what was done with how many people and hours (work
party), what is said, the open issues on the route put right on the way
(each is then done, by the report), and photos. It waits in the outbox and is
sent as a report, as on the pages; its photos are the report's.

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

The routes come area by area: those of the areas within 20 km of where you
stand and, from zoom 8, of those the map shows. Further out, with a
connection, the map draws all the routes from tiles, which cannot be tapped.
The page and the routes are kept on the phone as you use it, and so is the
map you have looked at (the latest 15,000 tiles), and the photos you have
opened. Before a trip, take the area's map along under **⋯**, **The map to
take along**: every tile of the coarser levels over the area, and the finer
ones within a kilometre of its routes, with its routes and places of both
seasons, all that is said of each route, its issues, its sign sites, when the
routes were seen to, its photos, small, and each route's GPX. The map comes as
WebP, a fifth of Kartverket's PNG: an area is some 50 to 90 MB, said beside it
before it is taken. Do it on Wi-Fi. A map taken along before as PNG is let go
when the area is brought up to date. **Bring up to date** fetches it again; **Let go** takes it off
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
- `GET /api/v1/basemap/topo/{z}/{x}/{y}.webp`: the same tile as WebP
  (quality 85: a fifth of the size, the lines and names as sharp to the eye),
  made once from the PNG and again when that is fetched anew. What the field
  page takes.
- `GET /api/v1/basemap/areas/{area}`: an area's map for a phone to take along,
  its tiles as `[z, x, y]` and about how much they weigh (`?brief=true`: how
  much, without the tiles). Worked out stretch by stretch, at most once an
  hour. Feature `field`.
- `stiflyt2 basemap fetch <area>`: fetch an area's map ahead, so that the first
  phone to take it along need not wait for Kartverket.

The feature is in no role when it comes: `stiflyt2 access give <email> field`
gives it to a person, `stiflyt2 access role editor --features …,field` to a role.
