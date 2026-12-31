# Route numbers

Every route has a number of its own, given once. The rules are in
ADR-008; this is how the register is used.

## The form

An area's three letters and a number: `har40`. A letter after the number for
a real alternative between the same places (`har40a`, `har40b`), and a `v`
after that for the winter route that goes with the summer route of the
number (`jot11v`). A code with a `/` in it (`hul19/2`) is a piece of a route
the tool made from a Turrutebasen route in several pieces: it is provisional
until the route is given a number, and is never told to Kartverket.

A route made from Turrutebasen keeps Turrutebasen's number as it is, also one
of another form. A number a person gives must be of the form.

## When a number is taken

- A route of ours has it, or has had it: in use, discontinued, withdrawn, or
  as an earlier code. A withdrawn route's number is not given to another
  route: books, signs and pages still name it. Made again from the same
  Turrutebasen route, a route has its number back. And a piece of the number
  (`hed1/bok`) is given it once the route in use that had it has been given a
  code of a piece itself (`hed1/lang`).
- Turrutebasen has it for another line: a route of Turrutebasen's with the
  number of which less than half is a route of ours. Whoever maintains it.
- It is kept back for a route to come. The route that takes the number uses it
  up.

Making a route, laying one out and changing a code are refused for a number
that is taken, saying what has it. When a summer route's number changes, its
winter route's follows, and both are checked.

## In the route editor

- **Change name, code, grading…** shows the area's next free number beside
  the code: a click puts it in.
- **Route numbers** in an area's list: every number of the area with what has
  it, the next free number, and the codes Turrutebasen has there that are no
  numbers (Oslomarka's `osl`). With the feature `numbers`, a number can be
  kept back for a route to come, saying what for, and let go again.
- **Odd things to look at** says where a route of ours has a number
  Turrutebasen has for another line, or a code that is no number.

## Every number of the country

**Route numbers** in the person menu (`/rutenumre`, `domain/numberlist.py`), for everybody let in: every number and what
has it, chosen among by words, area, association, state, season, whether it is gone through, and
whether an end is at no place (so that it is not said from where or to where it goes; a round trip has no such end). What is asked for is in
the address. **The line** chooses the routes in use whose line a person has yet to confirm: one that hangs together
wrongly (in pieces, branching, or going a stretch twice), one where what is in doubt is noted (the manual list), and
one nobody has gone through. **Order** puts them in that order, first in the list; what is in doubt is said on the row.
A route that is gone through is none of them. **Download as Excel** gives every row of it, with a filter on each column: number, name, from, to, km,
area, who looks after it, season, state, gone through, what to look at in the line, note, page on UT.no.

A row is a route of ours, in use or withdrawn, or a number none of them has: one a route had before (and what that is
now), one kept back, one only Turrutebasen has. An association is called as on DNT's own list, however it is spelt.
The km are on foot; what is over water is left out.

## Over HTTP and for an assistant

- `GET /api/v1/numbers?q=&area=&who=&state=&season=&done=&unnamed=&look=&order=&limit=`: the list; `GET /api/v1/numbers.xlsx` with the same.

- `GET /api/v1/numbers/{area}`: the register of the area.
- `GET /api/v1/numbers/{area}/next`: the next free number.
- `GET /api/v1/numbers/free/{code}?route=`: whether a route (or one to come)
  may have the number, and if not, why.
- `POST /api/v1/numbers/{area}/kept` `{why, code?}`: keep a number back (the
  next free one when none is given). Feature `numbers`.
- `DELETE /api/v1/numbers/kept/{code}`: let it go. Feature `numbers`.
- Assistant tools: `route_numbers` (the register of an area) and
  `keep_number` (feature `numbers`, dry by default).

The feature is in no role when it comes: `stiflyt2 access role editor
--features routes,signs,…,numbers` gives it to the route responsible.
