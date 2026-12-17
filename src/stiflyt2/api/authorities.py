"""Who manages the land the routes cross, over HTTP and for an assistant: the feature `authorities` (ADR-005).

All of it only looks, at public registers: the municipalities and counties, the protected areas, where reindeer
are herded and the wild reindeer areas. Along a route (or a part of it), at a spot or one of our places (a hut), and
for an area. The map draws the areas from tiles of their own.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from psycopg_pool import ConnectionPool
from pydantic import Field

from stiflyt2 import seasons
from stiflyt2.api import auth, mcp
from stiflyt2.domain import identity, places
from stiflyt2.domain.places import Invalid, NotFound
from stiflyt2.ops import authorities

V1 = "/api/v1/authorities"
May = Annotated[auth.Author, Depends(auth.may("authorities"))]
Metres = Annotated[float | None, Query(ge=0, le=1_000_000, description="Metres from the route's start")]


def register(app: FastAPI, read: ConnectionPool, write: ConnectionPool) -> None:
    @app.get(f"{V1}/along")
    def along(route: Annotated[str, Query(max_length=40)], _: May, from_m: Metres = None, to_m: Metres = None) -> dict:
        """Who manages the land a route crosses, in the order it crosses it, with where along it and how far: the
        municipalities and counties, protected areas, reindeer herding, wild reindeer areas and the heritage sites
        near it. The whole route, or the part from `from_m` to `to_m`."""
        with read.connection() as conn:
            try:
                return authorities.along(conn, route, from_m, to_m)
            except NotFound as e:
                raise HTTPException(404, str(e)) from e
            except Invalid as e:
                raise HTTPException(422, str(e)) from e

    @app.get(f"{V1}/at")
    def at(lon: Annotated[float, Query(ge=-180, le=180)], lat: Annotated[float, Query(ge=-90, le=90)], _: May) -> dict:
        """Who manages the land at a spot: a hut, a parking place, where something is to be done."""
        with read.connection() as conn:
            return authorities.at(conn, lon, lat)

    @app.get(f"{V1}/area")
    def area(area: Annotated[str, Query(pattern="^[A-Za-z]{3}$")], _: May,
             season: Annotated[seasons.Season, Query()] = seasons.SUMMER) -> dict:
        """Of an area's routes in use: who manages the land each crosses, and of each who manages land there, the
        routes that cross it."""
        with read.connection() as conn:
            return authorities.area(conn, area, season)

    @app.get(f"{V1}/tiles/{{z}}/{{x}}/{{y}}.mvt")
    def tile(z: int, x: int, y: int, _: May) -> Response:
        """A vector tile of the protected areas, where reindeer are herded and the wild reindeer areas."""
        if not (0 <= z <= 22 and 0 <= x < 2**z and 0 <= y < 2**z):
            raise HTTPException(404, "no such tile")
        with read.connection() as conn:
            body = authorities.tile(conn, z, x, y)
        return Response(body, media_type="application/vnd.mapbox-vector-tile", headers={"Cache-Control": "max-age=3600"})


def _lean(found: dict) -> dict:
    """What an assistant reads of it: not the lines of the route in each area."""
    if isinstance(found, dict):
        return {k: _lean(v) for k, v in found.items() if k != "lines"}
    if isinstance(found, list):
        return [_lean(v) for v in found]
    return found


class RouteAuthorities(mcp.Args):
    route: mcp.RouteRef
    from_km: float | None = Field(None, ge=0, le=1000, description="Only the part of the route from here (km from "
                                                                     "its start), e.g. where a work party is to be")
    to_km: float | None = Field(None, ge=0, le=1000, description="Only the part of the route to here (km from its start)")


@mcp.tool("Who manages the land a route crosses", feature="authorities")
def route_authorities(c: mcp.Call, a: RouteAuthorities) -> dict:
    """Who manages the land a route of ours crosses (in Norwegian «forvaltning»), in the order it crosses it, with
    where along it (metres from its start) and how far: the municipalities and their counties (a municipality decides
    on driving in the outfield, for staking a winter route or supplying a hut, and on building); the protected areas
    (national parks and the rest) with who manages each (a national park board, a protected area board, the county
    governor or the municipality), its regulation and fact sheet; where reindeer are herded (a Sami reindeer herding
    district, or a licensed tame reindeer company); the wild reindeer areas with their board, and the parts the
    herds calve, graze or migrate in, and when; and the heritage sites within 150 m, which the county municipality
    manages. The whole route, or a part of it. These are public registers: they say who and where, not what the
    rules ask of the work. Do not say what needs a permit: say who manages the land, and that the regulation and
    those who manage it say what may be done. `outside` is where the route is in no Norwegian municipality
    (abroad, or out at sea)."""
    route = mcp._route_id(c.conn, a.route)
    return _lean(authorities.along(c.conn, route, a.from_km * 1000 if a.from_km is not None else None,
                                   a.to_km * 1000 if a.to_km is not None else None))


class AuthoritiesAt(mcp.Args):
    place: str | None = Field(None, max_length=120, description="One of our places (a hut, a parking place): its name "
                                                                "or its id")
    at: mcp.Point | None = Field(None, description="Or a spot: longitude, latitude")


@mcp.tool("Who manages the land at a hut or a spot", feature="authorities")
def authorities_at(c: mcp.Call, a: AuthoritiesAt) -> dict:
    """Who manages the land at one of our places (a hut, a parking place) or at a spot: its municipality and county,
    the protected areas, reindeer herding and wild reindeer areas it lies in, and how many heritage sites are within
    150 m. For driving in to a hut (supplying a self-service hut), the municipality decides on driving in the
    outfield, and in a protected area those who manage it too; the way there is a route: ask `route_authorities`
    of it. Public registers: who and where, not what the rules ask."""
    if (a.place is None) == (a.at is None):
        raise places.Invalid("say a place or a spot, one of them")
    if a.at is not None:
        return authorities.at(c.conn, a.at[0], a.at[1])
    ref = a.place.strip()
    if not mcp.UUID.match(ref):
        found = [f for f in identity.lookup(c.conn, ref) if f["type"] == "place"]
        exact = [f for f in found if str(f["label"]).lower() == ref.lower()] or found
        if not exact:
            raise places.NotFound(f"no place of ours is called {ref}: `find` looks for it")
        ref = str(exact[0]["id"])
    return authorities.at_place(c.conn, ref)


class AreaAuthorities(mcp.Args):
    area: mcp.Area
    season: mcp.Season = seasons.SUMMER


@mcp.tool("Who manages the land an area's routes cross", feature="authorities")
def area_authorities(c: mcp.Call, a: AreaAuthorities) -> dict:
    """Of an area's routes in use: each route with the municipalities, protected areas, reindeer herding and wild
    reindeer areas it crosses, and each of those with the routes that cross it, the protected areas first. So that
    one who manages land there can be told at once of a season's work on all of them."""
    return authorities.area(c.conn, a.area, a.season)
