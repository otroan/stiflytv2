"""The winter over HTTP: when the winter routes are staked and open, and the tracks they were staked by
(`stiflyt2.ops.winter`). Looking is for everybody let in; saying is for one with the feature `winter`."""
from __future__ import annotations

import datetime as dt
from typing import Annotated

from fastapi import Depends, FastAPI, Path, Query
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field

from stiflyt2.api import auth
from stiflyt2.ops import undo, winter

V1 = "/api/v1/winter"
Keeper = Annotated[auth.Author, Depends(auth.may("winter"))]
Id = Annotated[str, Path(max_length=40)]
Routes = Annotated[list[Annotated[str, Field(min_length=1, max_length=40)]], Field(min_length=1, max_length=winter.MOST_ROUTES)]


class Said(BaseModel):
    routes: Routes = Field(description="The winter routes, by id or code")
    winter: int = Field(ge=2000, le=2200, description="The year the winter's spring is in: 2027 for 2026/27")
    staked_on: dt.date | None = None
    opens: dt.date | None = None
    closes: dt.date | None = None
    note: str | None = Field(None, max_length=400)


class Undo(BaseModel):
    txid: int | None = None


class Tie(BaseModel):
    routes: Routes = Field(description="The winter routes the track is the staking of, by id or code")
    winter: int | None = Field(None, ge=2000, le=2200, description="Left out: the winter of the day it was walked")


def register(app: FastAPI, read: ConnectionPool, write: ConnectionPool) -> None:
    @app.get(f"{V1}/periods")
    def periods(area: Annotated[str, Query(pattern="^[A-Za-z]{3}$")],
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

    @app.get(f"{V1}/undo")
    def would_undo(author: Keeper) -> dict:
        """What an undo would take back: your own latest decision in operations, whatever it was."""
        with read.connection() as conn:
            return {"last": undo.last(conn, author)}

    @app.post(f"{V1}/undo")
    def take_back(author: Keeper, body: Undo | None = None) -> dict:
        """Take your latest decision in operations back."""
        with write.connection() as conn:
            return undo.undo(conn, author, body.txid if body else None)

    @app.get(f"{V1}/routes/{{route}}")
    def of_route(route: Id) -> dict:
        """What is said of a winter route this winter and the winters before."""
        with read.connection() as conn:
            return winter.of_route(conn, route)

    @app.get(f"{V1}/tracks/{{track}}")
    def staking(track: Id) -> dict:
        """What a track is the staking of, and the winter routes it follows."""
        with read.connection() as conn:
            return winter.staking_of(conn, track)

    @app.post(f"{V1}/tracks/{{track}}")
    def tie(track: Id, body: Tie, author: Keeper) -> dict:
        """Say a track is where winter routes were staked one winter. A route not said to be staked that winter is
        said to be staked the day the track was walked."""
        with write.connection() as conn:
            return undo.kept_as_made(conn, author, lambda: winter.tie(conn, author, track, body.routes, body.winter))

    @app.delete(f"{V1}/tracks/{{track}}/{{route}}")
    def untie(track: Id, route: Id, author: Keeper) -> dict:
        """Say a track is not the staking of a route after all."""
        with write.connection() as conn:
            return undo.kept_as_made(conn, author, lambda: winter.untie(conn, author, track, route))
