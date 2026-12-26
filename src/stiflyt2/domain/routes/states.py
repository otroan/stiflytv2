"""A candidate made a route of ours, and what becomes of a route: reviewed, discontinued and taken up again, a
sketch, on the manual list, published or not; and an area's clean candidates made routes at once.
"""
from __future__ import annotations

from stiflyt2 import seasons
from stiflyt2.domain import numbers, whose
from stiflyt2.domain.places import AUTOMATIC, Conflict, Invalid, close_changeset
from stiflyt2.domain.routes.common import (
    _add_legs,
    _candidate,
    _edges_of,
    _event,
    _inherit,
    _refer,
    _route,
    _touch,
    owner_of,
)
from stiflyt2.domain.routes.ends import _to_places
from stiflyt2.say import tx
from stiflyt2.sql import rows as _rows


def make(conn, candidate_id: str, author: str, code: str | None = None) -> str:
    """Make a route candidate an owned route, of the candidate's season: a winter route from one of DNT's winter
    routes among Turrutebasen's ski trails, made of stretches of its own.

    The code is ours to choose. Left out, it is the candidate's label, which is
    marked as temporary when it is only a part label such as jot91/1.
    """
    candidate = _candidate(conn, candidate_id)
    if owner_of(conn, candidate_id):
        raise Conflict(tx("this candidate is already part of one of your routes"))
    code = (code or candidate["label"]).strip()
    if not code:
        raise Invalid(tx("a route needs a code"))
    unfit = seasons.code_fits(code.split("/")[0], candidate["season"])
    if unfit:
        raise Invalid(unfit)
    if conn.execute("SELECT 1 FROM core.route WHERE lower(code) = lower(%s) AND status = 'active'",
                    (code,)).fetchone():
        raise Conflict(tx("the code {0} is already used by another of your routes", code))
    route_id = str(conn.execute(
        "INSERT INTO core.route (code, code_provisional, reviewed, season) VALUES (%s, %s, %s, %s) RETURNING id",
        (code, "/" in code, False, candidate["season"])).fetchone()[0])
    _refer(conn, route_id, candidate)
    legs = _add_legs(conn, route_id, _edges_of(conn, candidate, author))
    numbers.check(conn, code, route_id=route_id, made_from=candidate["code"])
    numbers.use(conn, code, route_id, author)
    _event(conn, author, "route.made", route_id,
           {"candidate": candidate["label"], "code": code, "legs": legs})
    # A winter route ends at the huts, where Turrutebasen's line stops short of them.
    if candidate["season"] == seasons.WINTER:
        _to_places(conn, route_id, author)
    _inherit(conn, route_id, candidate_id, author)
    return route_id


def review(conn, route_id: str, version: int, author: str, done: bool = True) -> None:
    """A person says the route is done: looked at, and right as it is. Or not done after all.

    Nothing else sets this: a route that has been changed is not thereby finished.
    """
    route = _route(conn, route_id, version)
    if done and not conn.execute("SELECT 1 FROM core.route_leg WHERE route_id = %s LIMIT 1", (route_id,)).fetchone():
        raise Invalid(tx("{0} has no stretches: it is no route, and is withdrawn rather than done", route['code']))
    conn.execute("UPDATE core.route SET reviewed = %s WHERE id = %s", (done, route_id))
    _event(conn, author, "route.reviewed" if done else "route.reopened", route_id, {})
    if done and route["manual"]:         # looked at and right: what was for a person to look at is settled
        conn.execute("UPDATE core.route SET manual = NULL WHERE id = %s", (route_id,))
        _event(conn, author, "route.manual_off", route_id, {"was": route["manual"]})
    _touch(conn, route_id, author)


def discontinue(conn, route_id: str, version: int, author: str, why: str, since=None) -> None:
    """Say that the route is discontinued: given up in the terrain, and kept here.

    It stays a route of yours, with its line and its history. From now on it
    is left out of the network checks, the planner and what is handed on, and
    where it was made from a Turrutebasen route, Kartverket is asked to take
    its number off. Said again, the reason and the date are changed.
    """
    route = _route(conn, route_id, version)
    why = (why or "").strip()
    if not why:
        raise Invalid(tx("say why the route is discontinued"))
    since = conn.execute("SELECT coalesce(%s::date, current_date)", (since,)).fetchone()[0]
    conn.execute("UPDATE core.route SET discontinued_since = %s, discontinued_why = %s WHERE id = %s",
                 (since, why, route_id))
    _event(conn, author, "route.discontinued", route_id,
           {"why": why, "since": since.isoformat(),
            **({"was": {"why": route["discontinued_why"], "since": route["discontinued_since"].isoformat()}}
               if route["discontinued_since"] else {})})
    _touch(conn, route_id, author)


def take_up_again(conn, route_id: str, version: int, author: str) -> None:
    """The route is in use after all: it is no longer discontinued."""
    route = _route(conn, route_id, version)
    if not route["discontinued_since"]:
        raise Conflict(tx("the route is not discontinued"))
    conn.execute("UPDATE core.route SET discontinued_since = NULL, discontinued_why = NULL WHERE id = %s",
                 (route_id,))
    _event(conn, author, "route.taken_up_again", route_id,
           {"was": {"why": route["discontinued_why"], "since": route["discontinued_since"].isoformat()}})
    _touch(conn, route_id, author)


def sketch(conn, route_id: str, version: int | None, author: str, why: str) -> None:
    """Say that the route is a sketch: laid out roughly (by a script, from a guide) and not yet looked at. It is in
    none of the default views, and can be shown, greyed, and changed as any route. Said again, the reason changes."""
    route = _route(conn, route_id, version)
    why = (why or "").strip()
    if not why:
        raise Invalid(tx("say why the route is a sketch"))
    if conn.execute("SELECT sketch FROM core.route WHERE id = %s", (route_id,)).fetchone()[0] == why:
        return
    conn.execute("UPDATE core.route SET sketch = %s WHERE id = %s", (why, route_id))
    _event(conn, author, "route.sketched", route_id, {"why": why})
    _touch(conn, route["id"], author)


def promote(conn, route_id: str, version: int, author: str) -> None:
    """Make a sketch a route proper: it is shown as any route from then on, in use or discontinued as it says."""
    _route(conn, route_id, version)
    was = conn.execute("SELECT sketch FROM core.route WHERE id = %s", (route_id,)).fetchone()[0]
    if was is None:
        raise Conflict(tx("the route is no sketch"))
    conn.execute("UPDATE core.route SET sketch = NULL WHERE id = %s", (route_id,))
    _event(conn, author, "route.promoted", route_id, {"was": was})
    _touch(conn, route_id, author)


def to_manual(conn, route_id: str, version: int | None, author: str, why: str) -> None:
    """Put a route on the manual list: for a person to look at, saying what (what a script or an assistant could not
    settle). The maps draw it apart until the route is said to be done or the mark is taken away. Said again, what
    is to be looked at changes."""
    route = _route(conn, route_id, version)
    why = " ".join((why or "").split())
    if not why:
        raise Invalid(tx("say what a person is to look at"))
    if route["manual"] == why:
        return
    conn.execute("UPDATE core.route SET manual = %s WHERE id = %s", (why, route_id))
    _event(conn, author, "route.manual", route_id, {"why": why, **({"was": route["manual"]} if route["manual"] else {})})
    _touch(conn, route_id, author)


def off_manual(conn, route_id: str, version: int, author: str) -> None:
    """Take a route off the manual list: what was to be looked at has been, or is no longer to be."""
    route = _route(conn, route_id, version)
    if not route["manual"]:
        raise Conflict(tx("the route is not on the manual list"))
    conn.execute("UPDATE core.route SET manual = NULL WHERE id = %s", (route_id,))
    _event(conn, author, "route.manual_off", route_id, {"was": route["manual"]})
    _touch(conn, route_id, author)


def unpublish(conn, route_id: str, version: int, author: str, why: str) -> None:
    """Say that the route is not to be published: kept here, and not handed on.

    It stays a route of yours like any other: in the list, on the map, in the
    network checks. It is left out of what is handed to UT.no. Kartverket is
    asked for nothing new on its account, and where Turrutebasen has the route,
    to take its number off. Said again, the reason is changed.
    """
    route = _route(conn, route_id, version)
    why = (why or "").strip()
    if not why:
        raise Invalid(tx("say why the route is not published"))
    if why == route["unpublished_why"]:
        raise Conflict(tx("that is what is said of it already"))
    conn.execute("UPDATE core.route SET unpublished_why = %s WHERE id = %s", (why, route_id))
    _event(conn, author, "route.unpublished", route_id,
           {"why": why, **({"was": route["unpublished_why"]} if route["unpublished_why"] else {})})
    _touch(conn, route_id, author)


def publish(conn, route_id: str, version: int, author: str) -> None:
    """The route is to be published after all: handed on like the others."""
    route = _route(conn, route_id, version)
    if not route["unpublished_why"]:
        raise Conflict(tx("the route is published already"))
    conn.execute("UPDATE core.route SET unpublished_why = NULL WHERE id = %s", (route_id,))
    _event(conn, author, "route.published", route_id, {"was": route["unpublished_why"]})
    _touch(conn, route_id, author)


def withdrawn_by_a_person(conn) -> set[str]:
    """Labels of candidates whose route a person has withdrawn: not to be made again in bulk."""
    return {label for (label,) in conn.execute("""
        SELECT DISTINCT sr.detail->>'label' FROM history.event e
        JOIN core.source_reference sr ON sr.subject_type = 'route' AND sr.subject_id = e.subject_id
        WHERE e.type = 'route.retired' AND e.author <> %s""", (AUTOMATIC,))}


def withdrawn_why(conn) -> dict[str, str]:
    """Labels of candidates whose route a person withdrew saying why, and what they said (the latest)."""
    return {label: why for label, why in conn.execute("""
        SELECT DISTINCT ON (sr.detail->>'label') sr.detail->>'label', e.payload->>'why' FROM history.event e
        JOIN core.source_reference sr ON sr.subject_type = 'route' AND sr.subject_id = e.subject_id
        WHERE e.type = 'route.retired' AND e.author <> %s
        ORDER BY sr.detail->>'label', e.seq DESC""", (AUTOMATIC,)) if why}


def taken_out_by_a_person(conn) -> dict[str, str]:
    """Labels of candidates that a route of yours was made from and still says so: label -> that route's code.

    Where such a route no longer holds the candidate's segments, a person took
    them out of it: a stray bit with the route's number on it, away from the
    route. The candidate is then not a route waiting to be made yours.
    """
    return dict(conn.execute("""
        SELECT sr.detail->>'label', r.code FROM core.source_reference sr
        JOIN core.route r ON r.id = sr.subject_id AND r.status = 'active'
        WHERE sr.subject_type = 'route' AND sr.source_key = 'turrutebasen' AND sr.detail->>'label' IS NOT NULL"""))


def make_default(conn, area: str, maintainer: str | None = None) -> dict:
    """Make every clean summer route candidate of an area yours: one connected line with two ends. (Winter routes
    are made one at a time: Turrutebasen says nothing of their shape.)

    They are marked as not reviewed and keep the candidate's label as their
    code. Candidates in pieces or with extra ends are left for a person, as
    are those whose route a person has withdrawn, or has taken out of the
    route that was made from them. Given a maintainer, only the candidates
    Turrutebasen says that maintainer looks after, as `whose` compares names.
    """
    candidates = _rows(conn, f"""
        SELECT r.id, r.label FROM source_index.route r
        JOIN source_index.route_shape s ON s.route_id = r.id
        WHERE r.area_prefix = lower(%(a)s) AND s.shape = 'line' AND {whose.sql("r.maintainers", "r.id")}
        ORDER BY length(r.code), r.label""", {"a": area, **whose.params(conn, maintainer)})
    withdrawn = withdrawn_by_a_person(conn) | set(taken_out_by_a_person(conn))
    taken = {code for (code,) in conn.execute(
        "SELECT lower(code) FROM core.route WHERE status = 'active'")}
    done = {"made": 0, "kept": 0, "left withdrawn": 0, "code taken": 0}
    for c in candidates:
        if owner_of(conn, c["id"]):
            done["kept"] += 1
        elif c["label"] in withdrawn:
            done["left withdrawn"] += 1
        elif c["label"].lower() in taken:
            done["code taken"] += 1
        else:
            make(conn, c["id"], AUTOMATIC)
            taken.add(c["label"].lower())
            done["made"] += 1
    close_changeset(conn, AUTOMATIC)
    return done
