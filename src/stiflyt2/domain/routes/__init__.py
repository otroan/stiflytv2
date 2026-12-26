"""Owned routes and crossings (ADR-003).

Making a route ours turns each Turrutebasen segment it uses into an owned edge,
shared by every route that uses the segment, with nodes at the ends. A crossing
(water, glacier, other) is an owned edge too. A route is an ordered list of
legs over those edges, with a code and a name of its own.

Functions take an open connection (role stiflyt2_api), work inside the
author's changeset and record events. The caller commits.

The parts, each of which uses only those before it: `common` (the refusals, events, a route's graph and legs, the
candidates), `stretches` (a stretch, its revisions, the mapped lines), `pieces` (what is put into a route and taken
out), `lines` (lines and junctions changed by hand), `beside` (laid beside the mapped lines), `tracks` (laid on a
GPX track), `way` (a route laid out between points), `ends` (an end moved, a route sent by a spot), `states` (made,
reviewed, discontinued, published), `facts` (what is said of a route), `detail` (a route as the panel shows it, and
the lists) and `tiles` (the routes on the map). What other modules use is here, by the name it always had: a part's
own helpers that another module uses as well are among it (`_event`, `_graph`, `_Paths` and a few more).
"""
# What the routes' functions refuse with, and the author of what is done by itself, are places': here as well, by
# the names callers have them by.
from stiflyt2.domain.places import AUTOMATIC, Conflict, Invalid, NotFound
from stiflyt2.domain.routes.beside import (
    BESIDE_M,
    BESIDE_PASSES,
    BESIDE_RUN,
    BESIDE_SAME_M,
    BESIDE_STEP_M,
    BETWEEN_M,
    LAYING_S,
    SPIKE_LEAST_M,
    SPIKE_NEAR_M,
    SPIKE_STEP_M,
    compare_with_mapped,
    lay_beside,
)
from stiflyt2.domain.routes.common import (
    _LEN,
    ACCESS_M,
    BORDER_JOIN_M,
    CORRIDOR_M,
    CROSSINGS,
    KINDS,
    NODE_M,
    REACH_M,
    NoWay,
    _event,
    _graph,
    _graphs,
    fill_metadata,
    owner_of,
    season_of,
    spelling,
)
from stiflyt2.domain.routes.detail import detail, summaries
from stiflyt2.domain.routes.ends import (
    ALREADY_M,
    BESIDE_SHARED_M,
    BESIDE_SHARED_PART,
    JOINS_M,
    PASS_BY_M,
    ROUND_TRIP,
    TO_A_PLACE_M,
    move_end,
    send_via,
)
from stiflyt2.domain.routes.facts import (
    BOOK,
    GRADINGS,
    called,
    doubles,
    ends_named,
    from_the_book,
    grading_of,
    in_the_book,
    in_the_books,
    lead_on,
    name_from_ends,
    named_after,
    retire,
    set_leg,
    twin,
    update,
)
from stiflyt2.domain.routes.lines import (
    ALONG_M,
    DRAWN_POINTS,
    FOLD_JOIN_M,
    FREE,
    FREE_PULL_M,
    MOVE_M,
    PULL_M,
    SPLIT_END_M,
    TOGETHER_M,
    add_stretch,
    bend,
    merge_node,
    move_node,
    redraw,
    restore,
    split,
)
from stiflyt2.domain.routes.pieces import (
    absorb,
    add_crossing,
    add_piece,
    made_from,
    remove_leg,
    take_away,
)
from stiflyt2.domain.routes.states import (
    discontinue,
    make,
    make_default,
    off_manual,
    promote,
    publish,
    review,
    sketch,
    take_up_again,
    taken_out_by_a_person,
    to_manual,
    unpublish,
    withdrawn_by_a_person,
    withdrawn_why,
)
from stiflyt2.domain.routes.stretches import (
    VIA_REACH_M,
    _between,
    _line,
    _Paths,
    _trace,
    abroad,
    as_seen,
    latest,
    mapped_lines,
    set_stretch,
    snap,
    snap_meeting,
    snap_preview,
)
from stiflyt2.domain.routes.tiles import (
    OVERVIEW_BELOW,
    WEB_MERCATOR_WIDTH,
    WINTER_RANK,
    bounds,
    collection,
    lines_version,
    marks,
    tile,
)
from stiflyt2.domain.routes.tracks import TRACK_SIMPLE_M, on_track, tracks_along
from stiflyt2.domain.routes.way import (
    HOP_M,
    MAPPED_REACH_M,
    STRAIGHT_M,
    WAY_LINE_M,
    WAY_NODE_M,
    lay_out,
    lay_out_again,
    plan,
)
