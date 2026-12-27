"""What a sign is reckoned by: how much further is walked than the line, what a sign points to, how near is one
post, how far is near enough to walk on; the distance as a sign shows it, and the arrow read from where the post
stands.
"""
from __future__ import annotations

import math

from stiflyt2 import seasons

FACTOR = 1.05               # walked against the line, as v1 measured it
DESTINATIONS = ("hut", "parking")
ICE_EDGE = "glacier_edge"   # a place where a route steps onto the ice: somewhere a sign points to, and no end of a day
SAME_M = 30                 # junctions of one place this near each other share a post
ON_ROUTE_M = 50             # a sign site put at a spot is on the stretch of a route this near
OFF_JUNCTION_M = 15         # and at least this far from an end of the stretch that has a post: the junction's own site
OFF_END_M = 5               # and this far in from an end that has none, for its two ways to be told apart
PLACE_M = 150               # a destination clicked this near a place of ours is that place
NEARBY_M = 500              # a name in Stedsnavn this near a site with no name says where the site is
NEARBY_GROUPS = ["terreng", "ferskvann", "markslag", "sjø"]     # what lies in the terrain,
NEARBY_TYPES = ["seterStøl", "turisthytte", "hotell", "fjellgard", "bru", "klopp", "vad"]      # and what a walker steers by
NEAR_KM = 5                 # a hut nearer than this, as its sign says it, is one people walk on from
ONWARD_KM = 25              # and the post points on to where that hut's signs point, up to this far in all
STUB_M = 200                # in the winter all routes may leave a hut by one short stretch (their ends are carried on to
                            # it): walked in and out again, up to this far, it is not going back the way one came
NO_STRETCH = "00000000-0000-0000-0000-000000000000"     # a sign added by hand has no stretch of its own
POST_OUT_M = 4.0            # how far from the junction a post is assumed to stand
BEARING_OVER_M = 20         # which way a stretch leaves is taken over this far. (Over 50 m, tried 2026-12-03 so that
                            # a few metres' hook at a junction would not decide an arrow, one arrow in nine on the
                            # assumed posts came out the other way, two of them on signs already ordered: left at 20.)
AT_THE_EDGE_M = 100         # a sign nearer the ice or the boat than this gives no distance
# A sign site has no state of its own: its signs hang, are to be made, or are waiting to be put up. The one
# thing said of a site is that there are to be no signs there. (`ops.sign_site.status` holds it: 'rejected'.)
NO_SIGNS = "rejected"
_HANGS = {"høyre": 0, "venstre": 1}     # the order of the groups on a post
DIRECTIONS = ("venstre", "høyre")       # a sign's arrow is one of its two ends
COLOURS = ("trehvit", "grønn")
VIA = {"glacier": ("bre", "til brekanten"), "water": ("båt", "til båt")}
_LEN = "r.length_m"        # kept with the revision (d0028)

# What is about the winter's signs has a key that begins with this: a hut is one place in both seasons, and a post
# there in the winter is another post than the summer's. No id begins with a v, nor a kind of site.
WINTER_KEY = "v-"


def in_season(key: str, season: str) -> str:
    """A key (of a site, a post, a sign, or a junction) as it is said outside: the winter's marked as the winter's."""
    return f"{WINTER_KEY}{key}" if season == seasons.WINTER else key


def season_of(key: str) -> tuple[str, str]:
    """The season a key is of, and the key without the mark of it."""
    key = str(key)
    return (seasons.WINTER, key[len(WINTER_KEY):]) if key.startswith(WINTER_KEY) else (seasons.SUMMER, key)


def shown_km(metres: float | None, factor: float = FACTOR) -> float | None:
    """The kilometres a sign says: under 10 cut down to the half, from 10 rounded to the whole.

    Under half a kilometre it is cut down to the hundred metres, and is never
    less than that: "0.2 km" (decided 2026-11-17; v1 said 0.0).
    """
    if metres is None:
        return None
    km = metres / 1000 * factor
    if km < 0.5:
        return max(0.1, math.floor(km * 10 + 1e-9) / 10)
    return math.floor(km * 2) / 2 if km < 10 else float(round(km))


def bearing(a: tuple, b: tuple) -> float:
    """The compass bearing from a to b, in degrees."""
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360


def arrow(junction: tuple, post: tuple, leaves: float) -> str:
    """Which way a sign on the post points, as read by someone at the junction looking at the post: to the left or
    to the right, by the side its stretch leaves on. A sign has its arrow at one end or the other, so one that
    points nearly straight on past the post points to the side it leans to."""
    turn = (leaves - bearing(junction, post) + 180) % 360 - 180     # to the right is positive
    return "høyre" if turn >= 0 else "venstre"


def stands(junction: tuple, leaving: list[float]) -> tuple:
    """Where a post is assumed to stand: beside the junction, in the widest opening between the ways out."""
    ways = sorted(set(leaving))
    if not ways:
        towards = 0.0
    elif len(ways) == 1:
        towards = (ways[0] + 90) % 360
    else:
        gap, start = max(((b - a) % 360 or 360, a) for a, b in zip(ways, [*ways[1:], ways[0]], strict=True))
        towards = (start + gap / 2) % 360
    return (junction[0] + POST_OUT_M * math.sin(math.radians(towards)),
            junction[1] + POST_OUT_M * math.cos(math.radians(towards)))


def km_text(km: float | None) -> str:
    """Kilometres as a sign has them, by the sign manual: one decimal under 10 km, with a comma; none from 10."""
    return "" if km is None else f"{km:.1f}".replace(".", ",") if km < 10 else str(round(km))
