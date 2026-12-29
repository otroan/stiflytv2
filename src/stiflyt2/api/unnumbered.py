"""DNT's trails without a route number, over HTTP (`stiflyt2.ops.unnumbered`): all of it for one with the feature
`unnumbered`."""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field

from stiflyt2.api import auth, kept
from stiflyt2.api.params import AreaQuery
from stiflyt2.ops import undo, unnumbered

V1 = "/api/v1/unnumbered"
May = Annotated[auth.Author, Depends(auth.may("unnumbered"))]


class Said(BaseModel):
    segments: list[Annotated[str, Field(min_length=1, max_length=60)]] = Field(
        min_length=1, max_length=unnumbered.MOST, description="Turrutebasen's segments, by their ids")
    local: bool = Field(True, description="Local, and not ours; false: not local after all")


def register(app: FastAPI, read: ConnectionPool, write: ConnectionPool) -> None:
    @app.get(V1)
    def of_area(area: AreaQuery, _: May) -> dict:
        """An area's trails that Turrutebasen has as DNT's under no route number and that none of our routes runs
        over, as they hang together: those that reach a hut first, then the longest. What is said to be local is
        apart."""
        with read.connection() as conn:
            return kept.answer(conn, "unnumbered", (area.lower(),), lambda: unnumbered.area(conn, area))

    @app.put(f"{V1}/local")
    def say(body: Said, author: May) -> dict:
        """Say that trails are local and not ours, so that they are not asked about again; or that they are not."""
        with write.connection() as conn:
            return undo.kept_as_made(conn, author, lambda: unnumbered.say(conn, author, body.segments, body.local))
