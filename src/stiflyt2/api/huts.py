"""The huts, over HTTP (`stiflyt2.ops.huts`): looking is for one with the feature `huts` (everybody, unless said
otherwise); saying what a hut is, for one who changes the routes; making one a place, for one who changes the lines."""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field

from stiflyt2.api import auth, kept
from stiflyt2.api.params import AreaQuery, IdPath
from stiflyt2.ops import huts, undo

V1 = "/api/v1/huts"
May = Annotated[auth.Author, Depends(auth.may("huts"))]
Editor = Annotated[str, Depends(auth.editor)]
Liner = Annotated[str, Depends(auth.liner)]


class Said(BaseModel):
    number: int | None = Field(None, ge=1, description="Its number on UT.no; null: it is none of the huts there")
    kind: Literal["staffed", "self_service", "unstaffed", "food", "day", "emergency", "rental", "closed"] | None = None
    whose: Literal["dnt", "statskog", "private"] | None = None


class Skip(BaseModel):
    skip: bool = True


def register(app: FastAPI, read: ConnectionPool, write: ConnectionPool) -> None:
    @app.get("/api/v1/huts.geojson")
    def drawn(_: May) -> dict:
        """Every hut for the map: ours, and the others UT.no has, each with its kind and whose it is."""
        with read.connection() as conn:
            return kept.answer(conn, "huts", (), lambda: huts.collection(conn))

    @app.get(V1)
    def to_look_at(area: AreaQuery, _: May) -> dict:
        """What there is to settle of an area's huts: those that may be a hut of UT.no's with another name, those
        whose kind is not known, and DNT's huts that are no places of ours."""
        with read.connection() as conn:
            return kept.answer(conn, "huts-area", (area.lower(),), lambda: huts.to_look_at(conn, area))

    @app.get(f"{V1}/one")
    def one(_: May, place: Annotated[str | None, Query(max_length=40)] = None,
            number: Annotated[int | None, Query(ge=1)] = None) -> dict:
        """One hut, by its place or by its number on UT.no, with what UT.no says of it."""
        if (place is None) == (number is None):
            raise HTTPException(422, "say a place or a number, one of them")
        with read.connection() as conn:
            return huts.one(conn, place, number)

    @app.put(f"{V1}/places/{{place}}")
    def say(place: IdPath, body: Said, author: Editor) -> dict:
        """Say of a hut of ours which hut on UT.no it is, of what kind, or whose. What is left out stands."""
        with write.connection() as conn:
            return undo.kept_as_made(conn, author, lambda: huts.say(conn, author, place, body.model_dump(exclude_unset=True)))

    @app.put(f"{V1}/{{number}}/skip", status_code=204)
    def skip(number: int, body: Skip, author: Editor) -> Response:
        """Say that a hut on UT.no is not to be a place of ours, or that it may be after all."""
        with write.connection() as conn:
            undo.kept_as_made(conn, author, lambda: huts.skip(conn, author, number, body.skip))
        return Response(status_code=204)

    @app.post(f"{V1}/{{number}}/place", status_code=201)
    def make_place(number: int, author: Liner) -> dict:
        """Make a hut on UT.no a place of ours."""
        with write.connection() as conn:
            return huts.make_place(conn, author, number)
