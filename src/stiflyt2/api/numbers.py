"""The register of route numbers over HTTP, and for an assistant.

Looking at it is for everybody let in, as looking at the routes is. Keeping a number back for a route to come,
and letting one go, is the feature `numbers`. That a route's number is free is checked whenever a route is made
or its code changed (`domain/numbers.py`), for whoever does it.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI, Path, Query, Response
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field

from stiflyt2.api import auth, mcp
from stiflyt2.domain import numbers

V1 = "/api/v1/numbers"
May = Annotated[str, Depends(auth.may("numbers"))]
AreaPath = Annotated[str, Path(pattern="^[A-Za-z]{3}$")]
Code = Annotated[str, Path(max_length=40)]


class KeepBack(BaseModel):
    why: str = Field(min_length=1, max_length=400)
    code: str | None = Field(None, max_length=40)      # left out: the next free number of the area


def register(app: FastAPI, read: ConnectionPool, write: ConnectionPool) -> None:
    @app.get(f"{V1}/{{area}}")
    def area_register(area: AreaPath) -> dict:
        """The numbers of an area: what has each, numbers that are none, and the next free one."""
        with read.connection() as conn:
            return numbers.register(conn, area)

    @app.get(f"{V1}/{{area}}/next")
    def next_free(area: AreaPath) -> dict:
        """The number a new route of the area would get."""
        with read.connection() as conn:
            return {"area": area.lower(), "next": numbers.next_free(conn, area)}

    @app.get(f"{V1}/free/{{code}}")
    def free(code: Code, route: Annotated[str | None, Query(max_length=40)] = None) -> dict:
        """Whether a route (or one to come) may have the number, and if not, why."""
        with read.connection() as conn:
            why = None
            try:
                numbers.check(conn, code, route_id=route)
            except (numbers.Invalid, numbers.Conflict) as err:
                why = str(err)
            # A number kept back for a route to come may be taken by the one who means it: it is said.
            kept = None if why else numbers.why_taken(conn, code, route_id=route)
            return {"code": code, "free": why is None, "why": why or kept, "kept_back": bool(kept)}

    @app.post(f"{V1}/{{area}}/kept", status_code=201)
    def keep_back(area: AreaPath, body: KeepBack, author: May) -> dict:
        """Keep a number back for a route to come: the one given, or the next free one."""
        with write.connection() as conn:
            return numbers.keep_back(conn, area, author, body.why, body.code)

    @app.delete(f"{V1}/kept/{{code}}", status_code=204)
    def let_go(code: Code, author: May) -> Response:
        """Let a number that was kept back go."""
        with write.connection() as conn:
            numbers.let_go(conn, code, author)
        return Response(status_code=204)


# ---- For an assistant ----

class Numbers(mcp.Args):
    area: mcp.Area


@mcp.tool("The route numbers of an area, and the next free one")
def route_numbers(c: mcp.Call, a: Numbers) -> dict:
    """The register of route numbers of an area: each number with the routes of ours that have it or had it,
    Turrutebasen's routes with it, and whether it is kept back for a route to come; Turrutebasen's codes there that
    are no numbers; and the next free number. A number is given once: a withdrawn route's number is not given
    again, nor one Turrutebasen has for another line."""
    told = numbers.register(c.conn, a.area)
    for n in told["numbers"]:
        for t in n["turrutebasen"]:
            t.pop("season", None)
    return told


class KeepNumber(mcp.Args):
    area: mcp.Area
    why: str = Field(min_length=1, max_length=400, description="What the number is kept back for")
    code: str | None = Field(None, max_length=40, description="The number; left out, the next free one")
    dry_run: mcp.DryRun = True


@mcp.tool("Keep a route number back for a route to come", changes=True, feature="numbers")
def keep_number(c: mcp.Call, a: KeepNumber) -> dict:
    """Keep a number back for a route that is to come, saying why, so that it is not given to another. Only when
    the person asks for it. Dry, it says which number it would be."""
    return numbers.keep_back(c.conn, a.area, c.author, a.why, a.code)
