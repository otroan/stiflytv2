# Admin

Who is let in, as what, and what has been changed. Part of the reference to Stiflyt v2; the overview is the [README](../../README.md).

## What it shows

The page `/admin`, for one who has the feature `admin`, linked from the front
page ("Admin", beside Help) and from the route editor's foot:

- **People**: everybody let in, with their role, what they have been given
  beyond it or had taken from it, where what they may change is limited (areas,
  associations), when they were last here, how many changes they have made (in
  the last 30 days and in all), and the assistants and scripts that work as
  them: the assistants they have connected by signing in, and their tokens by
  name and when each was last used. A token itself is never shown.
- **What has been changed**: a person and a day at a time, newest first, over
  the last 7, 14, 30 or 90 days: how many changes, of what kinds, how (in the
  map, by an assistant, by a script), and the routes and places they were to.
- **Reported**: what people and assistants have said is missing or wrong in the
  tool (`report_gap`, "Tell us"), and nobody has looked at yet.
- **Roles** and what each is a bundle of, and the **features** and how each
  stands (off, given, for everybody), with whom each is given to or taken from.

It only shows. People, roles and features are changed from the command line
on the server (`stiflyt2 access …`), as the database's owner.

As every new feature, it is given to nobody until it is said:

    stiflyt2 access give <e-mail> admin

## Over the API

`GET /api/v1/admin` (people, roles, features), `GET /api/v1/admin/changes?days=14`,
`GET /api/v1/admin/reported[?everything=true]`. Each answers only one who has
the feature.
