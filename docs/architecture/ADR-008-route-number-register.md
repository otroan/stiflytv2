# ADR-008: A register of route numbers

Status: built 2026-12-10 (`src/stiflyt2/domain/numbers.py`, `api/numbers.py`;
domain migration `d0022`). Until DNT keeps a register of its own: "La oss
bygge inn registeret i verktøyet inntil videre".

## The problem

A route number lives in Turrutebasen, set by whoever maintains the route, and
nothing there keeps it unique. Going through DNT Oslo og omegn's areas we
found one line under two numbers (hul95 on hul24), numbers left on stray bits
of line, a number put on the crossing of two routes (ska77, ska79) or on the
halves of one (ska82, ska83), and in Oslomarka a net of paths most of which
carry only "osl". An area's three letters are shared by several associations
(Hardangervidda by four), and nobody hands out the numbers. In the tool a
code had only to be unique among the routes in use: a withdrawn route's
number could be given to another.

## Decision

1. **A number has one form**: an area's three letters, a number, a letter
   after it for a real alternative (har40a), and a v after that for the winter
   route that goes with the summer one (jot11v). A code with a / in it
   (hul19/2) is the tool's own for a piece of a route: provisional, never told
   to Kartverket, and no number of the register.
2. **A number is given once.** It is taken when a route of ours has it or has
   had it (in use, discontinued, withdrawn, or as an earlier code), when
   Turrutebasen has it for another line (a route of Turrutebasen's with the
   number of which less than half is a route of ours), whoever maintains that,
   or when it is kept back for a route to come. A route made again from the
   Turrutebasen route it was made from has its own number back.
3. **The register is worked out, not kept**: from our routes, their earlier
   codes (`core.alias`), Turrutebasen's routes of both seasons, and what is
   kept back. Only a number somebody means to use is kept, in
   `core.route_number`, saying why, until a route takes it or it is let go.
4. **The next free number** of an area is one above the highest number used
   there by anybody, letters left aside.
5. **It is checked where a code is given**: making a route (Turrutebasen's
   own number stands as it is, also one of another form), laying one out,
   and changing a code (and the winter route's that follows it). A refusal
   says what has the number.
6. **Keeping a number back and letting it go is the feature `numbers`**.
   Looking at the register is not a feature. The area's checks say where a
   route of ours has a number Turrutebasen has for another line, or a code
   that is no number.

## Not decided

- Who hands out numbers per area, when an area is shared by associations:
  for now whoever holds the feature. Limits per area are not built.
- Whether DNT, or Kartverket, wants a national register. Then this one hands
  over what it knows and follows that one.
- Oslomarka (osl) is left aside: a net of marked paths with destinations on
  the signs, not numbered routes.
