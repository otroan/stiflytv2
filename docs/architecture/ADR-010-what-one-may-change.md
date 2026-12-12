# ADR-010: What one may change, limited to areas and associations

Status: built 2026-12-12 (`src/stiflyt2/scope.py`; import migration `0036`).
The first of what must be in place before DNT's other associations come in.

## The problem

Until now an editor could change every route in the country. That was right
while one route responsible worked on DNT Oslo og omegn's areas. With 20 to 30
associations it is not: an area contact for Breheimen should change only
there, and in an area several associations share (Hardangervidda, by four) one
association's editor should not change another's routes. Asked on 2026-11-23;
made the first step on 2026-12-12, before the rest of DNT's routes are taken in.

## Decision

1. **A person may be limited**, to some areas (their three letters) and to the
   routes of some associations (as the routes name who maintains them, "DNT |
   DNT Oslo og omegn"), or both. No limit is everything, as before. Looking is
   not limited. The limit is the person's own, beside their role and features
   (`access.person.may_areas`, `may_maintainers`); set from the command line
   (`stiflyt2 access limit`).
2. **Checked once, where every change passes**: as a change is about to be
   kept (the connection's commit), from what it touched, as the undo logs have
   it by the transaction's id. So the pages, the assistants, undo and every
   endpoint are checked alike, and nothing has to be remembered endpoint by
   endpoint. What runs from the command line and at night is not checked.
3. **What a change reaches**: a route, its stretches, what it is made from;
   every route over a stretch, a junction or a place it moves; the area and the
   route of an issue, report, photo, track, sign site or number kept back; the
   routes at a junction or on a stretch where a sign, a post or a sign point is.
4. **A route is one's own** where its area (its code's letters, or an area it is
   added to) is one of one's areas, and one of one's associations maintains it
   or a stretch of it. A route that names nobody yet is anybody's in its area.
   It must be one's own as it was and as it is: giving one's route to another
   association, or taking another's, is not one's alone to do.
5. **Refused, nothing of it is kept**, and the person is told what it reached
   and what they may change: "this reaches bre62, which you may not change: you
   may change the routes in bre that DNT | Mine maintains. Ask one who may
   change both to do it". A stretch shared with another association's route is
   for one who may change both.
6. **The pages say it**: the foot of the front page and of the route editor
   says what one may change (`may_change` in `/api/v1/auth/me` and
   `/api/v1/editing`).

## Not decided

- A page where each association's own administrator lists its people and their
  limits: the command line only, for now.
- Whether the pages should hide what one may not change, rather than refuse it.
- Places that no route reaches (a hut not yet on a route) are anybody's.
- Sign orders and the hand-over to Kartverket and UT.no per association.
