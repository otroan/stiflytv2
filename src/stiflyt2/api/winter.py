"""The winter over HTTP: when the winter routes are staked and open, and the tracks they were staked by
(`stiflyt2.ops.winter`). Looking is for everybody let in; saying is for one with the feature `winter`."""
from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field

from stiflyt2.api import auth, ops_undo
from stiflyt2.api.params import AreaPath, AreaQuery, IdPath
from stiflyt2.ops import stakingmap, undo, winter

V1 = "/api/v1/winter"
Keeper = Annotated[auth.Author, Depends(auth.may("winter"))]
Routes = Annotated[list[Annotated[str, Field(min_length=1, max_length=40)]], Field(min_length=1, max_length=winter.MOST_ROUTES)]


class Said(BaseModel):
    routes: Routes = Field(description="The winter routes, by id or code")
    winter: int = Field(ge=2000, le=2200, description="The year the winter's spring is in: 2027 for 2026/27")
    staked_on: dt.date | None = None
    opens: dt.date | None = None
    closes: dt.date | None = None
    note: str | None = Field(None, max_length=400)



class Tie(BaseModel):
    routes: Routes = Field(description="The winter routes the track is the staking of, by id or code")
    winter: int | None = Field(None, ge=2000, le=2200, description="Left out: the winter of the day it was walked")


def register(app: FastAPI, read: ConnectionPool, write: ConnectionPool) -> None:
    @app.get(f"{V1}/periods")
    def periods(area: AreaQuery,
                winter_: Annotated[int | None, Query(alias="winter", ge=2000, le=2200)] = None,
                on: dt.date | None = None) -> dict:
        """The winter routes of an area, each with when it is staked and open the winter asked for (this one), where
        it stands on the day asked for (today), and the tracks it was staked by."""
        with read.connection() as conn:
            return winter.periods(conn, area, winter_, on)

    @app.put(f"{V1}/periods")
    def say(body: Said, author: Keeper) -> dict:
        """Say of winter routes one winter when they are staked, open from and until, and a word: what the body has
        is set (null takes it away), what it leaves out stays. Many routes at once, as an area's."""
        said = body.model_dump(include=set(winter.FIELDS) & body.model_fields_set)
        with write.connection() as conn:
            return undo.kept_as_made(conn, author, lambda: winter.say(conn, author, body.routes, body.winter, said))

    ops_undo.register(app, V1, auth.may("winter"), read, write)

    @app.get(f"{V1}/map/{{area}}", response_class=HTMLResponse)
    def staking_map(area: AreaPath, on: Annotated[str | None, Query(max_length=10)] = None,
                    paper: Literal["A4", "A3", "A2", "A1"] = "A3") -> HTMLResponse:
        """The staking map of an area, to print: its staked winter routes with the kilometres between the huts, and
        the huts by what kind they are. With a day (2027-03-15), as it is that day. An empty day is none."""
        try:
            day = dt.date.fromisoformat(on) if on else None
        except ValueError as err:
            raise HTTPException(422, "on: a day, as 2027-03-15") from err
        with read.connection() as conn:
            return HTMLResponse(stakingmap.render(stakingmap.gather(conn, area, day), paper))

    @app.get(f"{V1}/routes/{{route}}")
    def of_route(route: IdPath) -> dict:
        """What is said of a winter route this winter and the winters before."""
        with read.connection() as conn:
            return winter.of_route(conn, route)

    @app.get(f"{V1}/tracks/{{track}}")
    def staking(track: IdPath) -> dict:
        """What a track is the staking of, and the winter routes it follows."""
        with read.connection() as conn:
            return winter.staking_of(conn, track)

    @app.post(f"{V1}/tracks/{{track}}")
    def tie(track: IdPath, body: Tie, author: Keeper) -> dict:
        """Say a track is where winter routes were staked one winter. A route not said to be staked that winter is
        said to be staked the day the track was walked."""
        with write.connection() as conn:
            return undo.kept_as_made(conn, author, lambda: winter.tie(conn, author, track, body.routes, body.winter))

    @app.delete(f"{V1}/tracks/{{track}}/{{route}}")
    def untie(track: IdPath, route: IdPath, author: Keeper) -> dict:
        """Say a track is not the staking of a route after all."""
        with write.connection() as conn:
            return undo.kept_as_made(conn, author, lambda: winter.untie(conn, author, track, route))
