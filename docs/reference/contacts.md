# Who maintains, and who to ask there

A maintainer's name leads to its association, and for one with the feature `contacts` to the people to ask in it
(module `stiflyt2/ops/contacts.py`). Part of the reference to Stiflyt v2; the overview is the
[README](../../README.md).

## The associations

Wherever the pages say who maintains (an area's overview, a route, and both in the route editor), the name is a link to
the association's page on dnt.no, with the e-mail address the association has for everybody beside it. Which
association a name is, is told as for [the trails without a number](unnumbered.md): Turrutebasen spells each in many
ways. "DNT" alone is none. A local association with no address of its own is shown with that of the one it belongs to.

The pages and addresses are in `domain/association_pages.py`, read from <https://www.dnt.no/dnt-der-du-er/> on
2026-12-31 (155 associations, 120 with an address) and looked over. An address that is a person's is not among them.

## The people

Who sees to the marking is seldom on an association's page. In an area's overview, under **Who to ask in the
associations**, one with the feature `contacts` writes down a person: name, telephone, e-mail address, and what they see
to, for all of the association or for the area only. They are then shown on the association's routes there too, those
for the area first.

They are details about people, and are kept so:

- Only those with the feature see them: the roles editor and area contact (`omradekontakt`) have it, others are given
  it by name. One limited to some areas or associations (ADR-010) writes down only for those.
- They are in no list, export or trail base, and not in the practice copy.
- They are not in the undo log, and an event says only that somebody was written down, changed or taken out, in which
  association and area. What is taken out is gone, but for the backups of the days before.
- Tell whoever is written down that they are.

## Over the API

- `GET /api/v1/associations`, for everybody signed in: `associations` (name, the one it belongs to, page, address) and
  `names` (which of them each maintainer's name is).
- `GET /api/v1/contacts`, `POST /api/v1/contacts`, `PUT` and `DELETE /api/v1/contacts/{id}`: with the feature.

Kept in `ops.association_contact` (import migration `0053`).
