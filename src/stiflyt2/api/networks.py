"""The trail networks near the towns, over HTTP (`stiflyt2.ops.networks`): to look at, for one with the feature
`networks`. A network is made, and its boundary drawn, from the command line so far (`stiflyt2 networks keep`)."""
from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI
from psycopg_pool import ConnectionPool

from stiflyt2.api import auth, kept
from stiflyt2.ops import hungsigns, networks

V1 = "/api/v1/networks"
May = Annotated[auth.Author, Depends(auth.may("networks"))]


def register(app: FastAPI, read: ConnectionPool) -> None:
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
        was last read; and what is odd about them. `junction` is of the network's answer from the same data."""
        with read.connection() as conn:
            return kept.answer(conn, "network-signs", (str(network_id),), lambda: hungsigns.of_network(conn, str(network_id)))
