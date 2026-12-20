# The morning e-mail

One e-mail in the morning, to each who has switched it on, when there is something to tell them about the routes of
their areas (the feature `digest`, module `stiflyt2/digest.py`; M3 of the [review](../plan/review-2026-12.md)).

## What it tells

- **New issues and notices**: what others have said on the routes of one's areas since the e-mail before (or since
  it was switched on): the route, the kind, what was said, by whom and when; for a notice, from and until when; and
  a link to it on the front page.
- **Notices that end within a week** (closed, warning) on those routes: each once, the morning it comes within the
  week, so that somebody puts the date on or lets it end. Moved on, it is told again when it comes within a week
  again.

Not told: what one said oneself; what one may not see (the issues, to one without the feature `issues`); what lies
outside one's areas. An area is told with the routes added to it from other areas. When there is nothing, nothing
is sent. It is in Norwegian.

## Who gets it

Each switches it on and off for themselves, in the menu at the top right of every page ("Morning e-mail"); it is
off until then (decided 2026-12-20). It goes to the address one signs in with, and is of the areas one chose on the
front page ("Your areas…"); with none chosen, nothing comes, and the menu says so. The feature is for all who are let
in (import migration `0041`).

From the command line (on the server, as the database's owner):

    stiflyt2 digest on someone@example.org     # switch it on for someone
    stiflyt2 digest off someone@example.org
    stiflyt2 digest show someone@example.org   # what their next e-mail would say, were it made now
    stiflyt2 digest send [--dry-run]           # send them all: the nightly job

## When

Last in the nightly refresh (`deploy/refresh-nightly.sh`, from 07:00 UTC), after the sources, the heights and the
trail base: about 08 in Norway. `access.profile.digest_since` is both whether it is on (NULL: off) and when what the
next e-mail tells begins; each e-mail moves it on to when it was made. One that could not be sent does not move it,
and what it would have told comes the next morning. A run that fails is kept with the feedback ("the morning
e-mail"), and the page says so.

It is sent by the server's SMTP settings (`STIFLYT2_SMTP_*`, from `STIFLYT2_ALERT_FROM`), the same as the alerts to
whoever looks after the server (`stiflyt2/mail.py`, one way of sending for both).

## Over the API

`PUT /api/v1/profile/digest` `{"on": true|false}` switches one's own on or off; `GET /api/v1/profile/digest` is what
the next would say (where it is off, of the last week). `GET /api/v1/auth/me` says in `profile.digest` whether it is
on.

## Not yet

Told at once (a bridge that is out) rather than the next morning; inspections and work parties that fall due (asked
about and left out, 2026-12-20); a choice of what to be told.
