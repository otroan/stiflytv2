"""The trail networks near the towns, over HTTP (`stiflyt2.ops.networks`): to look at for one with the feature
`networks`, and for one with `network-signs` to say what places the signs point to. A network is made, and its boundary drawn, from the command line so far (`stiflyt2 networks keep`)."""
from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field

from stiflyt2.api import auth, kept
from stiflyt2.ops import hungsigns, networks, signplaces, undo

V1 = "/api/v1/networks"
May = Annotated[auth.Author, Depends(auth.may("networks"))]


Says = Annotated[auth.Author, Depends(auth.may("network-signs"))]


class Place(BaseModel):
    id: UUID | None = Field(None, description="A place on the list, to change it; none: a new one")
    name: str = Field(min_length=1, max_length=80, description="As it is to stand on the signs")
    words: list[Annotated[str, Field(min_length=1, max_length=120)]] = Field(default_factory=list, max_length=60, description="Every word signs have for it now")
    main: bool = Field(False, description="A main place: signed from further off")
    no_place: bool = Field(False, description="The words are no place to come to (Rundtur)")
    lon: float | None = Field(None, ge=-180, le=180)
    lat: float | None = Field(None, ge=-90, le=90)


def register(app: FastAPI, read: ConnectionPool, write: ConnectionPool) -> None:
    @app.get(V1)
    def listed(_: May) -> list[dict]:
        """The trail networks there are: name, who looks after each, and its boundary."""
        with read.connection() as conn:
            return networks.listed(conn)

    @app.get(f"{V1}/{{network_id}}")
    def network(network_id: UUID, _: May) -> dict:
        """A network's stretches, from junction to junction, and its junctions and ends, as Turrutebasen has the trails
        now. The numbers of the stretches and the junctions hold for this answer only."""
        with read.connection() as conn:
            return kept.answer(conn, "network", (str(network_id),), lambda: networks.network(conn, str(network_id)))

    @app.get(f"{V1}/{{network_id}}/signs")
    def signs(network_id: UUID, _: May) -> dict:
        """The signs that hang in the network, by the places they hang at, as DNT Oslo's sign database had them when it
        was last read; what is odd about them; the places they point to, as a person has said them (`places`); and what
        the signs suggest for that list (`suggested`). `junction` is of the network's answer from the same data."""
        with read.connection() as conn:
            return kept.answer(conn, "network-signs", (str(network_id),), lambda: hungsigns.of_network(conn, str(network_id)))

    @app.put(f"{V1}/{{network_id}}/sign-places")
    def keep(network_id: UUID, body: Place, author: Says) -> dict:
        """Keep a place that signs point to: its name, where it is, and the words signs have for it. A word is of one
        place: another that had it loses it."""
        at = (body.lon, body.lat) if body.lon is not None and body.lat is not None else None
        with write.connection() as conn:
            return {"id": undo.kept_as_made(conn, author, lambda: signplaces.keep(
                conn, author, str(network_id), body.id and str(body.id), body.name, body.words, main=body.main, no_place=body.no_place, at=at))}

    @app.post(f"{V1}/{{network_id}}/sign-places/suggested")
    def keep_suggested(network_id: UUID, author: Says) -> dict:
        """Put on the list, as they stand, the places the signs suggest where the map and most of the distances
        agree on where it is (`sure`). Each can be changed or taken off after."""
        with write.connection() as conn:
            return {"kept": undo.kept_as_made(conn, author, lambda: hungsigns.keep_suggested(conn, author, str(network_id)))}

    @app.delete(f"{V1}/{{network_id}}/sign-places/{{place_id}}")
    def drop(network_id: UUID, place_id: UUID, author: Says) -> dict:
        """Take a place off the list. Its words are among what the signs suggest again."""
        with write.connection() as conn:
            undo.kept_as_made(conn, author, lambda: signplaces.drop(conn, author, str(network_id), str(place_id)))
            return {}
