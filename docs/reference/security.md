# Security: what is done, and what was looked at

A review of the whole tool on 2026-12-26, before more people are let in (the area contacts). What it found, and what
was put right, is here; and what stands as it is, with why.

## Who gets in, and what they may do

- **Signing in**: Google, for the people on the list only (`access.person`); a signed session cookie (`SameSite=Lax`,
  `Secure` behind HTTPS), kept 30 days. A token for a script or an assistant is kept as its digest, never shown.
  Assistants sign in with OAuth (ADR-007): PKCE, and back only to an address the client named, letter for letter.
- **What one may do** is features (ADR-005) and where (ADR-010): every endpoint that changes asks for its feature,
  and refuses a request another site's page makes in the browser (its `Origin`); the cookie is not sent with one
  anyway (`SameSite`), and a body is read as JSON only when it says it is.
- **Who is let in** is changed only through functions of the database's owner that check the one asking (M8, import
  migration `0043`): the service may not write in `access`, and nobody changes their own access.

## What is sent in

- Every request has a size it may not pass (`api/limits.py`: files 50 MB, signing in 64 kB, the rest 10 MB), refused
  before it is read.
- A file is taken in by what it is, not what it is called (a report's files by their first bytes; photos are decoded,
  tracks parsed), and kept by its checksum, not its name. A report's file and a track are sent back as a download,
  never shown as a page.
- The database is asked with parameters. Where a name is put into a question (a table, a column), it is the code's own
  or one of a fixed list (a sign's fields), never what was sent in.

## What is sent out

- The pages are built of text, never of HTML made from what people said (`el` puts in text; the route card escapes).
- Every answer says it is not to be shown inside another site's page (`X-Frame-Options: DENY`), that its type is
  what it says (`X-Content-Type-Options: nosniff`), and tells no other site the address it was opened from
  (`Referrer-Policy: strict-origin-when-cross-origin`; others are told the
  service's address and no more, as OpenStreetMap gives no map tiles to one who says nothing) (`limits.Hardened`).
- **A content security policy** (`limits.policy`, since 2026-12-26): a page runs the tool's own script files and
  nothing written into it (no page has any since F12; the route card's and the sign sheet's print buttons are wired
  by `static/print.js`), and loads from the tool, the base maps (Kartverket, OpenStreetMap) and the bucket the photos
  are in. MapLibre's workers come from `blob:` addresses; styles set by a script on an element are let through. No
  form is held to the tool, as signing an assistant in goes on from a form here to the assistant's own address.
  `STIFLYT2_CSP` says how: `enforce`, `report` (the default: the pages do what they do, and what the policy would
  have stopped is told as a fault in the page, `watchFaults` in `common.js`, kept with the feedback), or `off`.
  The walk in the browser holds the pages to it, and fails on anything it stops.
- A spreadsheet the tool makes (the year's sums) says a name a spreadsheet would take for a formula as text.

## The libraries

`requirements.lock` is checked against the known vulnerabilities on every push (`.github/workflows/tests.yml`, job
`audit`, pip-audit). On 2026-12-26 it found two, neither of which touches the tool, named in the job with why:
Pillow's `ImageMath` (not used) and zeep's WS-Security signature checking (the property register is asked with a
password over HTTPS, and checks no signature; zeep 5 has the fix, and is taken when the property register can be
tried with it).

## Left

- **For the server's owner**: a size limit in Caddy as well; versioning or an object lock on the bucket; archiving the
  database's write-ahead log; an outside check of `/api/v1/alive` (the review's R items).
- **The content security policy held to** (`STIFLYT2_CSP=enforce`, or `enforce` the default) once the pages have
  been used for some days with it only reporting, and nothing was told.
- **Limiting how often** one may ask: signing in is Google's; the rest is for people on the list.
