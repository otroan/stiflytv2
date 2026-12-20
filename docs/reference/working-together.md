# Working together

Saving and discarding, undo, putting a route back, sign-in and roles, who else is at work, and what the tool refuses. Part of the reference to Stiflyt v2; the overview is the [README](../../README.md).

## Save or discard: an item of work

Every change goes to the server the moment it is made, and is there for
others too. What you have changed in the map since you last saved is your
**item of work**: usually one route, sometimes two that are joined or share a
junction. A yellow box at the top of the map counts it ("3 changes not saved,
to jot116/1 and jot116/2") and lights up each time a change has taken, so a
pulled line that did nothing is seen to have done nothing.

- **Save** says the changes are to stay, and ends the item. "Done with this
  route" saves too.
- **Discard** takes all of it back in one go. Redo brings the changes back
  one at a time, and they are then not saved again. Where somebody else (or
  an assistant in your name) has since changed the same stretches or
  junctions, the box says so and the item cannot be discarded as a whole.
- **Leaving the route** (the list, previous and next, a search, a click on
  another route's line, Close, the way to the front page) asks which: save
  and go on, discard and go on, **same job: keep going**, or stay. "Same
  job" is for work that spans routes: what you change on the next route is
  counted with the rest, and saved or discarded as one.
- A change made with no route open and nothing else waiting (a place
  renamed, proposals approved, a route made yours) is no item to come back
  to: it is saved as it is made. Undo takes it back all the same.

It is not a draft: nothing is held back until you save. The item is your open
changeset on the server (`core.changeset`), so it is there after the page is
loaded again and in another browser. Only a person at the map has one. What
an assistant or a script changes in your name is saved as it is made (decided
2026-12-03): nobody presses Save for them, and their changes would otherwise
pile up as an item nobody ends. Each has its own undo all the same, and what
they change on top of yours still stands in the way of discarding yours. A
route's panel says when somebody else has changes to it that are not saved,
and a saved item is named after what it changed ("jot116/1, jot116/2: 4
changes"). Click the count to see the changes one by one. After a change the
page reads anew only the stretches that changed (each has a mark,
`GET /api/v1/owned/routes.marks`, that is another when anything the map says
of it is), not every line of every area. Over the API: `GET /api/v1/work`,
`POST /api/v1/work/save`, `POST /api/v1/work/discard`,
`GET /api/v1/work/others`.

## Getting out of changes that went wrong

Three things, all at the top of the map:

- **Undo** takes your latest change back; again, the one before.
- **Latest changes** lists your changes in the map that stand, newest first,
  with the time of each. "Back to before this" on one of them takes it and
  every change of yours after it back, in one go. What others changed in
  between stays; where one of their changes touches the same stretches or
  junctions, the list says so and nothing is taken back from there.
- **Redo** brings back what you took back last, one change at a time and in
  the order they were made, so going back too far costs nothing. Once you
  change something else, that stands in its place and there is nothing left
  to bring back. A change is not brought back over a later change by someone
  else to the same stretches or junctions.

Over the API: `GET /api/v1/undo/recent`, `POST /api/v1/undo/back` with the
`txid` to go back before, `GET` and `POST /api/v1/redo`. A change taken back
before 2026-11-19 cannot be brought back: nothing was kept for it.

## Putting a route back as it was

Undo at the top of the map takes back the latest change, whatever it was and
whoever made it, and goes back in order. When the changes you want gone lie
under changes to other routes, use "Put it back as it was…" under a route's
history instead. It lists the changes to that route and its line that can be
taken back, newest first. Choose how far back: that change and every later
change to the route are taken back, and what was done to other routes in
between stays. (A change to a stretch the route shares counts as a change to
its line, whichever route was open when it was made.)

Where a later change to another route touches the same stretches or
junctions, taking the route back would lose it or leave it hanging. Then
nothing is done, and the list says what stands in the way: take that back
first, with Undo. Over the API: `GET /api/v1/owned/routes/{id}/changes` and
`POST /api/v1/owned/routes/{id}/back` with the `txid` to go back before.

## More than one person

**Who gets in.** Reached through the proxy, nobody gets anything without
signing in with Google as a person listed in `access.person`; a reader looks,
an editor changes. People are listed from the command line on the server
(`stiflyt2 access add|remove|list`), as the database's owner: the service
reads the list and cannot change it. A program acts as a person with a token
(`stiflyt2 access token`), and what it does is recorded as that person's,
come in through an assistant (`mcp`) or a script (`api`). Without a Google
client set, the service is local: it answers only on localhost, as the editor
named in `STIFLYT2_EDITOR`. How to switch sign-in on is in
[Parallel deployment](../architecture/deployment.md).

**Seeing the pages as somebody else does.** One who may change things can
have the pages shown as for one who may do less: "Show the pages as" at the
foot of the left side, for an editor as operations or as a reader, for
operations as a reader. It is the server that answers as to that role, so
what is refused is refused there and not only hidden. The choice is the
tab's, a stripe says so for as long as it lasts, and it only ever goes
downwards. Programs with a token are not affected.

**Roles, features and flags** ([ADR-005](../architecture/ADR-005-features-roles-and-flags.md)).
What a person may use is a set of features: `routes` (change what is said
about the routes and the places), `lines` (change where the routes go) and
`signs` (decide about signs); every new part of the tool is one more. A role
is a bundle of them, and three things decide what somebody has:

    stiflyt2 access roles                                  # the roles, and what each is a bundle of
    stiflyt2 access role sign-orderer --features signs     # a role of your own making
    stiflyt2 access add kari@example.org "Kari Nordmann" --role sign-orderer
    stiflyt2 access give kari@example.org routes           # one person, one feature more than the role
    stiflyt2 access deny kari@example.org signs            # or one less; `as-role` leaves it to the role again
    stiflyt2 access features                               # every feature: how it stands, who has it
    stiflyt2 access feature signs off                      # off, given, or all (everybody who is let in)
    stiflyt2 access why kari@example.org                   # what she has, and which of the three decided it

**What is said, and where the routes go** (2026-12-20). `routes` without
`lines` lets one change all that is said about the routes and their states
(name, code, who maintains them, grading, descriptions in both directions,
done, discontinued, not published, a sketch made a route proper, the manual
list, where a route leads on), what is said of a stretch (what kind of ground,
marked, signed, who maintains it), and the places' names, kinds and reviews.
It does not let one change their lines: an end, a way round, a junction, a
line laid on a path or a track or drawn by hand, a stretch divided, taken out
or joined over water, a route made from Turrutebasen, laid out or withdrawn,
a route put back from its history, a repair approved, or where a place lies,
its arrival points, and places made one or withdrawn. The editor role has both.
For one who is new to the tool and is to be at home in it first:

    stiflyt2 access give anne@example.org routes
    stiflyt2 access deny anne@example.org lines

The route editor then offers no handles on the lines (nothing on the map can
be dragged) and none of those tools, and the server refuses them, for an
assistant too, with a sentence that says why.

The server refuses what one lacks, and the pages show only what one has. A
change bites within 20 seconds. "Show the pages as" offers every role that
has some of what you have yourself.

**Undo is your own.** Undo in the map takes back your latest change made in
the map, and Redo brings back what you took back. What others have done since stays, and so does what an assistant did
in your name: the assistant takes that back, or the route is put back from
its history. Where a later change by someone else touches the same stretches,
the undo is refused and says what stands in the way.

**Seeing each other.** The page asks every few seconds whether anything has
been changed. When it has, the lines, the list and the open route are brought
up to date, and the foot of the left side says who it was. A change to a
stretch carries the revision the map had of it, and is refused when somebody
has changed the stretch in the meantime.

**What one may change** can be limited, person by person, to some areas and to
the routes of some associations (ADR-010): `stiflyt2 access limit kari@…
--areas bre,jot --maintainer "DNT | DNT Oslo og omegn"`, and `--none` to take
the limit away; `stiflyt2 access list` shows it. An association is one however
the routes spell it ("DNT | DNT Oslo og Omegn" and "DNT Oslo og omegn" are
one): `stiflyt2 access associations` lists the associations the routes name,
with their spellings, their routes by area and who is limited to them, and a
name no route has yet is said as the limit is set. Looking is not limited. Each
change is checked as it is kept, from what it touched: one that reaches a route
outside (a stretch shared with another association's route, a junction where
another's routes meet) is refused, and nothing of it is kept. The foot of the
pages says what one may change.

**At night.** A copy of what is yours is written at 03:50 UTC
(`deploy/backup-nightly.sh`, the newest 14 kept), and the viewer starts again
after a reboot. The copy also leaves the server: the newest 14 of each kind go
to the bucket (`stiflyt2 files nightly`, under `backups/`), with the photos and
tracks; a copy that does not get there is reported like a copy that fails.
Until 2026-12-12 they were also pushed to a private git repository; it stopped
taking them when the copy of what is yours grew past GitHub's 100 MB a file.
Putting a copy back is `stiflyt2 overlay restore <file> --database <name>`, for
`overlay.dump` and `tool.dump` alike; tried from a fresh clone of the pushed
copy into the test database on 2026-11-17, and the tool copy
of 2026-11-23 into the test database the same day. When the nightly check of the sources or the copy did not run
or failed, the page says so to an editor (`GET /api/v1/health`, and `stiflyt2
health` on the server).

**Told without opening the page.** After each nightly job `stiflyt2 health
--alert` sends what the page would warn of, the same warning at most once in
20 hours: by e-mail (`STIFLYT2_ALERT_TO`, `STIFLYT2_ALERT_FROM`,
`STIFLYT2_SMTP_HOST`, `_PORT` (587 with STARTTLS, or 465), `_USER`,
`_PASSWORD`), and/or as plain text posted to a web address
(`STIFLYT2_ALERT_URL`, such as a push service's topic). With neither set,
nothing is sent. The copy at 03:50 and the check at 07:00 each send, so either
tells when the other has stopped; a server that is down altogether tells
nothing. `stiflyt2 health --trial` sends a trial by the ways set up, and
nothing else.

The server's provider blocks mail going out on ports 25 and 465, so mail is
sent through an account elsewhere on port 587. With Gmail: `smtp.gmail.com`,
port 587, the account as `_USER`, and an app password of the account (it needs
2-step verification) as `_PASSWORD`, put in `.env` by the account's owner. A way to send that fails is kept with the feedback, and the page says
so.

A new person starts with "How to use this" at the foot of the left side
(`/guide`).

## Practising: a copy where nothing is real

With the feature `practice` (given to a person by name: `stiflyt2 access
give <email> practice`), and where a practice copy is set up
([deployment](../architecture/deployment.md), "A practice copy"), the foot of
both pages has **Practise in a copy**, and one who only looks in the real one
is offered it in a line under the band at the top too. Chosen, it holds for the tab one is
in: the same pages, on a copy of everything, where one's role may be more
than in the real one (an observer in the real one can be an editor there).
The band is dark green in place of red, and a line under it says "Practice
copy", when it was made, and **Back to the real routes**. Nothing done there
changes the real routes, is told to Kartverket or handed to UT.no, and it is
all gone when the copy is made anew. The planner, the trips and who owns the
ground are not in it. A new tab starts among the real routes.

An assistant practises by being given `/practice/mcp` in place of `/mcp`,
with the same token: its tools are the same, and it is told at once that
what it changes is not real.

## What the tool refuses, and what people say is missing

Whoever looks after the tool gets to know where people get stuck without
being told. The server keeps, in `feedback.entry`:

- **refused**: every time the tool says no, with the sentence the person was
  given, what was asked, by whom, and about which route;
- **failed**: every error and every question that took too long, with its
  trace, and faults in the page itself;
- **reported**: what a person writes under "Something wrong or missing
  here?" at the bottom of the left side (the route that is open and the part
  of the map in view are noted with it), and what an assistant reports when
  it cannot do what it was asked (`POST /api/v1/feedback`).

Changes taken back within two minutes are read out of the undo log and
listed with them.

```sh
.venv/bin/stiflyt2 feedback                # what nobody has looked at: people's words first, then by how often
.venv/bin/stiflyt2 feedback show 41        # every entry that says the same as 41, with what was asked
.venv/bin/stiflyt2 feedback seen 41        # looked at: it leaves the list, with all that say the same
.venv/bin/stiflyt2 feedback fixed 41 c0ffee1
.venv/bin/stiflyt2 feedback --all
```

Entries that say the same thing, numbers and ids aside, are one line with a
count. This is about the tool, not about the routes: it is no part of the
overlay, and `overlay reset` leaves it. A database from before this needs
the two statements at the top of `migrations/import/versions/0005_feedback.py`
run by its owner before `alembic upgrade head`.

## Who else is at work now: a feature of its own

At the foot of the front page and of the route editor, a line says who else
has one of the pages open now, where, and how much they have changed and not
yet saved: "Also here now: **Kari Nordmann** (route editor, har, har13, 3
not saved)". Before you start on a route, you can see whether somebody is
already at it.

Signing in lasts for weeks, so who is signed in says little; what is shown
is who has a page open. Each page says where it is every 20 seconds, while
it is in front (a page in a tab behind others says nothing), and somebody
whose page has said nothing for 90 seconds is gone. It is kept in the
service's memory and nowhere else: nothing about who was here when is
written down, and a restart empties it until the pages have spoken again.

Only those who have the feature `presence` are shown, and only they see the
others: being seen comes with seeing. An assistant or a script acting for
somebody is not somebody at work in the pages, and is not shown.

    stiflyt2 access give you@example.org presence                  # one person
    stiflyt2 access role editor --features routes,signs,presence   # or everybody with a role

Over the API: `POST /api/v1/here` with where the page is (`page`, `area`,
`route`, `site`), answered with the others.
