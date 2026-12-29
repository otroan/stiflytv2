"""The route card and the area map over HTTP: pages to print. Whoever is let in may make one.

A part that is a feature of its own is on it only for one who has that feature. Asking the register who owns the
ground is kept as any other lookup is.
"""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import FastAPI, Query, Request
from fastapi.responses import HTMLResponse
from psycopg_pool import ConnectionPool

from stiflyt2.api import auth
from stiflyt2.api.params import AreaPath
from stiflyt2.ops import areamap, chapter, landowners, routecard

V1 = "/api/v1/routecard"


def register(app: FastAPI, read: ConnectionPool, write: ConnectionPool) -> None:
    @app.get(f"{V1}/{{route}}", response_class=HTMLResponse)
    def card(route: str, request: Request,
             parts: Annotated[str | None, Query(alias="with", max_length=300,
                                                description="The parts on it, with commas between: " + ", ".join(routecard.PARTS))] = None) -> HTMLResponse:
        """A route on one page: its facts, and the parts asked for (by default those chosen by default)."""
        person = auth.person_of(request)
        chosen = routecard.chosen(parts, person.has)
        with read.connection() as conn:
            found = routecard.gather(conn, route, chosen, notices=person.has("issues"))
        owners = None
        if "owners" in chosen:
            with read.connection() as conn:
                owners = landowners.along(conn, route)
            units = [p["id"] for p in owners["properties"] if p["id"]]
            if units:
                with write.connection() as conn:
                    landowners.asked_by(conn, auth.Author(person.name or "", person.through, person.email),
                                        f"{found['code']} (route card)", units)
                owners = landowners.with_owners(owners, owners["properties"])
        return HTMLResponse(routecard.render(found, owners, person.name))

    @app.get("/api/v1/areamap/{area}", response_class=HTMLResponse)
    def area_map(area: AreaPath, paper: Literal["book", "A4", "A3", "A2", "A1"] = "A3",
                 under: Literal["relief", "topo"] = "relief") -> HTMLResponse:
        """The area map, to print: the summer routes with their numbers, the huts by what kind they are, roads and
        names, on shaded relief as the guidebook's maps were, or on Kartverket's map."""
        with read.connection() as conn:
            found = areamap.gather(conn, area)
        return HTMLResponse(areamap.render(found, paper, under))

    @app.get("/api/v1/chapter/{area}", response_class=HTMLResponse)
    def guidebook(area: AreaPath, draft: bool = False, as_: Annotated[bool, Query(alias="as")] = False) -> HTMLResponse:
        """A chapter of a guidebook, a trial: the area's map over two pages, its huts, and its routes one by one with
        their texts. A draft unless it is asked for `as=1` without `draft`: then with neither old texts nor what lacks."""
        with read.connection() as conn:
            found = chapter.gather(conn, area)
        return HTMLResponse(chapter.render(found, draft or not as_))
