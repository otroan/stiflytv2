"""Signs: where a post stands, what its signs say, and the orders taken out.

Everything a sign says is worked out from the routes as they are now, each
time it is asked for:

- **A post** stands where a route ends, where three ways or more meet, and
  at a hut or a parking place that a route passes. Junctions of one place
  within `SAME_M` of each other share a post. A place with junctions
  further apart has a post at each: one sign site, several posts. A person
  can also put a sign site at a spot on a route that is no junction.
- **A sign** points along one stretch out of the junction, to the next hut
  or parking place on a route that leaves that way, or to the end of that
  route if it ends first. Never past a hut, and never to a junction on the
  way (decided 2026-11-16). Routes that go the same way to the same
  place share a sign; two routes that reach it by different ways have a
  sign each, though they set out along one stretch. At an end point (a
  place where a route ends, never a junction on the way) with the next hut
  near (under `NEAR_KM`), people walk on: the post also points to where the
  signs at that hut point, as far as `ONWARD_KM` in all (decided 2026-11-17,
  from the post at Viva: Sprongdalshytta is 2.5 km off, and the post points
  on to Arentzbu and Sota sæter). A person can add a destination the routes
  do not give: a place nearer than the next hut, or further on. It points
  the shortest way there. And a post may carry a sign with the name of the
  place, where nothing else says where one is.
- **The distance** is the metres along the route times a factor for what is
  walked more than the line (1.05, as v1 measured it from GPX tracks), cut
  down to the half kilometre under 10 km and rounded to the whole from 10;
  under half a kilometre, to the hundred metres ("0.2 km").
  Where the way leads over a glacier or by boat it is the distance to the
  edge of the ice or to the boat, and the sign says so.
- **The arrow** is worked out from where the post stands. A sign points
  along its stretch; read by someone standing at the junction and looking
  at the post, that is to the left or to the right. A sign's arrow is one of
  its two ends: there is none that points straight ahead. Move the post to
  the other side of the path and the arrows turn.

On a post the signs hang as the sign manual has it: the place's name on
top, the signs that point right together and those that point left
together, and of signs that point the same way the one with the longest
distance on top.

Most signs hang where they are to hang already. An order is the signs a
person has marked to be made: the worn one here, the two there that say
something that is no longer so, now and then all the signs of a site that
is new. What an order held is kept as it was, and a sign that has been ordered is
waiting until a person says it is up.

What is kept (`ops`) is what a person has decided: that a site has no signs,
where a post stands, another arrow, text, distance or colour, a sign taken
out, a further post; and each order as it was taken out. With a post a
person has placed is kept which way each sign on it pointed then: when the
routes are mended and an arrow comes out the other way, the sign says that
it has turned, until the post is moved or the arrows are said to be right. A sign is found
again by the junction it is at, the stretch it points along and where it
points to, all three ids of the routes' own, which hold when the routes are
mended.

The routes are never changed from here.

**The winter's signs** are worked out the same way from the winter routes, on posts of their own: also at a hut both
seasons lead to, the winter's post is another than the summer's, and what is decided about one is not said of the
other. What is about the winter's signs has a key that begins with `v-`. A winter route's end that is at no place has
no post (decided 2026-12-27).

The parts, each of which uses only those before it: `common` (what a sign is reckoned by), `made` (a sign as one that is
made: orders, the list for the maker, whether it is up; shared with the trail networks' signs), `network` (the routes as
the signs see them), `sites` (the sites and signs the routes give), `worked` (what people have decided laid over
them: the listing), `decided` (what a person decides), `orders` and `adrift` (what was decided about something no
longer there). What other modules use is here, by the name it always had.
"""
from stiflyt2.ops.signs.adrift import adrift, forget, move
from stiflyt2.ops.signs.common import (
    AT_THE_EDGE_M,
    BEARING_OVER_M,
    COLOURS,
    DESTINATIONS,
    DIRECTIONS,
    FACTOR,
    ICE_EDGE,
    NEAR_KM,
    NEARBY_GROUPS,
    NEARBY_M,
    NEARBY_TYPES,
    NO_SIGNS,
    NO_STRETCH,
    OFF_END_M,
    OFF_JUNCTION_M,
    ON_ROUTE_M,
    ONWARD_KM,
    PLACE_M,
    POST_OUT_M,
    SAME_M,
    VIA,
    arrow,
    bearing,
    in_season,
    km_text,
    season_of,
    shown_km,
    stands,
)
from stiflyt2.ops.signs.decided import (
    add_destination,
    add_post,
    add_site,
    arrows_at,
    mark,
    mark_up,
    remember_arrows,
    remove_site,
    set_post,
    set_sign,
    set_site,
)
from stiflyt2.ops.signs.made import COLUMNS, as_workbook, lines
from stiflyt2.ops.signs.orders import order, order_rows, orders, take_out_order
from stiflyt2.ops.signs.worked import areas, listing, sign_key, turned
