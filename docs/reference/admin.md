# Admin

Who is let in, as what, and what has been changed. Part of the reference to Stiflyt v2; the overview is the [README](../../README.md).

## What it shows

The page `/admin`, for one who has the feature `admin`, in the person menu at
the right end of the red band ("Admin"). It has the band of the other pages:
the stone and the name lead back to the front page.

- **People**: everybody let in, with their role, what they have been given
  beyond it or had taken from it, what they may change, when they were last
  here, how many changes they have made (in the last 30 days and in all), and
  the assistants and scripts that work as them: the assistants they have
  connected by signing in, and their tokens by name and when each was last
  used. A token itself is never shown. What one may change is what the
  service lets through: routes, their lines and places with `routes` and
  `lines`, what is said of them with `routes` alone, signs with `signs`,
  and issues, reports, photos and tracks with either of those and the feature
  too; then where, if that is limited. One with neither changes nothing, and
  it says so ("looks only"), whatever else they may look at.
- **The nightly refresh**: when the sources were last checked and the routes
  and places last copied, what there is to warn of (as the route editor's foot
  says it), and each source: when last checked and last brought in, and how
  last night's checks went.
- **Waiting at Kartverket**: what Kartverket is to be asked to change in
  Turrutebasen for it to say what our routes say, in sum: of the summer's foot
  routes and the winter's ski trails, how many changes of each kind, of how
  many route numbers, and the areas with most. Worked out from Turrutebasen as
  last fetched; it takes a minute, so it is kept for an hour.
- **Disk and bucket**: free space on the disk, the database's size, and the
  files of photos, tracks, books and copies on the disk and in the bucket,
  with how many wait to go there.
- **What has been changed**: a person and a day at a time, newest first, over
  the last 7, 14, 30 or 90 days: how many changes, of what kinds, how (in the
  map, by an assistant, by a script), and the routes and places they were to.
- **Reported**: what people and assistants have said is missing or wrong in the
  tool (`report_gap`, "Tell us"), and nobody has looked at yet.
- **Roles** and what each is a bundle of, and the **features** and how each
  stands (off, given, for everybody), with whom each is given to or taken from.

## Changing who is let in

Since 2026-12-26 (M8) one with the feature changes who is let in from the page:
**Add a person** (the address they sign in with, their name, their role), and
for each person **Change**: their name and role, each feature given whatever
the role says, taken from them, or as the role says, the areas and the
associations' routes they may change (empty: everywhere), and **Take off the
list** (their tokens stop working; what they changed stays under their name).
**Changes to who is let in** lists who changed what, newest first.

The service may not write in `access` itself. Each change goes through a
function of the database's owner (import migration `0043`: `admin_person`,
`admin_remove`, `admin_grant`, `admin_limit`), which asks first whether the one
asking, by the address they signed in with, has the feature `admin` by the same
rules the service follows, refuses a change to their own access (another with
`admin` makes it, so nobody shuts themselves out), and keeps the change in
`access.change_log`. Over the API: `POST /api/v1/admin/people`,
`PATCH|DELETE /api/v1/admin/people/{e-mail}`,
`PUT /api/v1/admin/people/{e-mail}/features/{feature}` (`{"given": true|false|null}`),
`PUT /api/v1/admin/people/{e-mail}/limit` (`{"areas": [...], "maintainers": [...]}`),
`GET /api/v1/admin/access-changes`.

What the roles are a bundle of, and how a feature stands as a whole (off, given,
for all), are still changed from the command line on the server
(`stiflyt2 access …`), as the database's owner; so are tokens.

As every new feature, it is given to nobody until it is said:

    stiflyt2 access give <e-mail> admin

## Over the API

`GET /api/v1/admin` (people, roles, features), `GET /api/v1/admin/nightly`,
`GET /api/v1/admin/kartverket`, `GET /api/v1/admin/storage`,
`GET /api/v1/admin/changes?days=14`, `GET /api/v1/admin/reported[?everything=true]`. Each answers only one who has
the feature.
