"""The register of route numbers over HTTP, and for an assistant.

Looking at it is for everybody let in, as looking at the routes is. Keeping a number back for a route to come,
and letting one go, is the feature `numbers`. That a route's number is free is checked whenever a route is made
or its code changed (`domain/numbers.py`), for whoever does it.
"""
from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Path, Query, Response
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field

from stiflyt2 import seasons
from stiflyt2.api import auth, kept, mcp
from stiflyt2.api.params import AreaPath
from stiflyt2.domain import numberlist, numbers

V1 = "/api/v1/numbers"
May = Annotated[str, Depends(auth.may("numbers"))]
Code = Annotated[str, Path(max_length=40)]


State = Literal["in use", "discontinued", "unpublished", "sketch", "withdrawn", "before", "kept back", "turrutebasen"]


class Asked:
    """What of the list a person has asked for: the same for the page and for the workbook."""

    def __init__(self, q: Annotated[str | None, Query(max_length=200, description="Words: of a number, a name, a place, an association")] = None,
                 area: Annotated[str | None, Query(pattern="^[A-Za-z]{3}$")] = None, who: Annotated[str | None, Query(max_length=200)] = None,
                 state: State | None = None, season: seasons.Season | None = None, done: bool | None = None,
                 unnamed: Annotated[bool | None, Query(description="Routes with an end that is at no place")] = None,
                 look: Annotated[Literal["any", "broken", "noted", "new"] | None, Query(description="Routes in use whose line a person has yet to confirm: "
                     "any; broken: it hangs together wrongly; noted: what is in doubt is noted; new: nobody has gone through it")] = None,
                 order: Annotated[Literal["number", "look"], Query(description="look: what has to be confirmed first")] = "number") -> None:
        self.by = {"words": q, "area": area, "who": who, "state": state, "season": season, "done": done, "unnamed": unnamed, "look": look, "order": order}


class KeepBack(BaseModel):
    why: str = Field(min_length=1, max_length=400)
    code: str | None = Field(None, max_length=40)      # left out: the next free number of the area


def register(app: FastAPI, read: ConnectionPool, write: ConnectionPool) -> None:
    def of_all(conn) -> list[dict]:
        return kept.answer(conn, "numberlist", (), lambda: numberlist.listed(conn))

    @app.get(V1)
    def every_number(asked: Annotated[Asked, Depends()], limit: Annotated[int, Query(ge=1, le=5000)] = 300) -> dict:
        """Every route number of the country, by what has it: the first of those asked for, how many there are and how far
        they go. `choices`: the areas, associations and states there are to choose among. With an area: its next free number."""
        with read.connection() as conn:
            rows = of_all(conn)
            free = numbers.next_free(conn, asked.by["area"]) if asked.by["area"] else None
        found = numberlist.chosen(rows, **asked.by)
        states = {s: sum(r["state"] == s for r in rows) for s in numberlist.STATES}
        return {"count": len(found), "metres": sum(r["metres"] or 0 for r in found if r["state"] == "in use"), "next": free, "rows": found[:limit], "choices": {
            "areas": [{"area": a, "name": n} for a, n in sorted({(r["area"], r["area_name"] or "") for r in rows})],
            "who": sorted({w for r in rows for w in r["who"]}), "states": {s: n for s, n in states.items() if n}}}

    @app.get("/api/v1/numbers.xlsx")
    def as_workbook(asked: Annotated[Asked, Depends()]) -> Response:
        """The same as an Excel list, every row of it."""
        with read.connection() as conn:
            found = numberlist.chosen(of_all(conn), **asked.by)
        name = "-".join(filter(None, ("rutenumre", asked.by["area"], date.today().isoformat())))
        return Response(numberlist.workbook(found), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})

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
