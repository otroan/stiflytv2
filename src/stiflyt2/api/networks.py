"""The trail networks near the towns, over HTTP (`stiflyt2.ops.networks`): to look at for one with the feature
`networks`, and for one with `network-signs` to say what places the signs point to. A network is made, and its boundary drawn, from the command line so far (`stiflyt2 networks keep`)."""
from __future__ import annotations

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Depends, FastAPI
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field

from stiflyt2.api import auth, kept, ops_undo
from stiflyt2.ops import hungsigns, netsigns, networks, signplaces, undo
from stiflyt2.ops.netgraph import Graph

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


Lon, Lat = Annotated[float, Field(ge=-180, le=180)], Annotated[float, Field(ge=-90, le=90)]
Words = Annotated[str, Field(max_length=120)]


class Spot(BaseModel):
    lon: Lon
    lat: Lat


class NewSite(Spot):
    name: Annotated[str, Field(min_length=1, max_length=120)]


class TakeOver(BaseModel):
    numbers: list[Annotated[str, Field(max_length=20)]] = Field(min_length=1, max_length=40, description="The sign database's numbers of the signs at one place")


class Site(BaseModel):
    name: Words | None = None
    back_text: Annotated[str, Field(max_length=400)] | None = Field(None, description="What is on the back of its signs; empty: its name")
    at: Spot | None = Field(None, description="Where it is on the trails")
    post: Spot | None = Field(None, description="Where the post stands: the arrows follow")
    assumed: bool = Field(False, description="Nobody has said where the post stands")
    verified: bool | None = Field(None, description="Somebody has looked at where the post stands, and its arrows are right")


class Line(BaseModel):
    place: UUID | None = Field(None, description="A place on the network's list: how far it is, is worked out")
    text: Words | None = Field(None, description="Words of its own, where it is no place on the list")
    km: Annotated[float, Field(gt=0, le=200)] | None = Field(None, description="A distance said by hand")


Direction = Literal["venstre", "høyre", "begge", "ingen"]


class NewSign(BaseModel):
    lines: list[Line] = Field(min_length=1, max_length=3)
    direction: Direction | None = Field(None, description="Which way it points; none: as worked out from where the post stands")
    two_sided: bool = False


class Sign(BaseModel):
    lines: list[Line] | None = Field(None, max_length=3)
    direction: Direction | None = None
    two_sided: bool | None = None
    state: Literal["ok", "renew", "remove", "new", "unknown"] | None = None
    checked: date | None = None
    to_order: bool | None = None
    why: Words | None = None


class Up(BaseModel):
    signs: list[UUID] = Field(min_length=1, max_length=500)
    up: bool = True


class Note(BaseModel):
    note: Annotated[str, Field(max_length=400)] | None = None


class Shown(BaseModel):
    tenths: bool | None = Field(None, description="To the tenth of a kilometre; else to the half, as in the mountains")
    factor: Annotated[float, Field(ge=1, le=1.5)] | None = Field(None, description="What is walked against what the line measures")


def register(app: FastAPI, read: ConnectionPool, write: ConnectionPool) -> None:
    ops_undo.register(app, V1, auth.may("network-signs"), read, write)      # before the addresses that take an id

    def change(author, act) -> dict:
        """Do it, saved as made; `act` is given the connection."""
        with write.connection() as conn:
            done = undo.kept_as_made(conn, author, lambda: act(conn))
            return {"id": done} if isinstance(done, str) else {}

    def graph(conn, network_id: UUID) -> Graph:
        return Graph(networks.network(conn, str(network_id)))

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

    # ---- The signs a person says. ----
    @app.post(f"{V1}/{{network_id}}/sites", status_code=201)
    def add_site(network_id: UUID, body: NewSite, author: Says) -> dict:
        """A new place for signs: at the junction by the spot, or on the trail there."""
        return change(author, lambda conn: netsigns.add_site(conn, author, str(network_id), graph(conn, network_id), body.lon, body.lat, body.name))

    @app.post(f"{V1}/{{network_id}}/sites/take-over", status_code=201)
    def take_over(network_id: UUID, body: TakeOver, author: Says) -> dict:
        """Make the signs of the sign database that hang at one place ours, to change them here."""
        return change(author, lambda conn: netsigns.take_over(conn, author, str(network_id), graph(conn, network_id), body.numbers))

    @app.patch(f"{V1}/{{network_id}}/sites/{{site_id}}")
    def set_site(network_id: UUID, site_id: UUID, body: Site, author: Says) -> dict:
        """Say something else of a sign place: its name, the back of its signs, where it is, where its post stands."""
        return change(author, lambda conn: netsigns.set_site(
            conn, author, str(network_id), str(site_id), graph(conn, network_id), name=body.name, back_text=body.back_text,
            at=body.at and (body.at.lon, body.at.lat), post=body.post and (body.post.lon, body.post.lat), assumed=body.assumed, verified=body.verified))

    @app.delete(f"{V1}/{{network_id}}/sites/{{site_id}}")
    def drop_site(network_id: UUID, site_id: UUID, author: Says) -> dict:
        """Take a sign place away. Signs taken over from the sign database are shown as it has them again."""
        return change(author, lambda conn: netsigns.drop_site(conn, author, str(network_id), str(site_id)))

    @app.post(f"{V1}/{{network_id}}/sites/{{site_id}}/signs", status_code=201)
    def add_sign(network_id: UUID, site_id: UUID, body: NewSign, author: Says) -> dict:
        """A new sign at a sign place, with up to three lines."""
        return change(author, lambda conn: netsigns.add_sign(
            conn, author, str(network_id), str(site_id), [x.model_dump() for x in body.lines], direction=body.direction, two_sided=body.two_sided))

    @app.patch(f"{V1}/{{network_id}}/net-signs/{{sign_id}}")
    def set_sign(network_id: UUID, sign_id: UUID, body: Sign, author: Says) -> dict:
        """Say something else of a sign. What is not given stays; an arrow given as null is worked out again."""
        said = body.model_dump(exclude_unset=True)
        said = {k: v for k, v in said.items() if v is not None or k in ("direction", "why", "checked")}
        return change(author, lambda conn: netsigns.set_sign(conn, author, str(network_id), str(sign_id), said))

    @app.delete(f"{V1}/{{network_id}}/net-signs/{{sign_id}}")
    def drop_sign(network_id: UUID, sign_id: UUID, author: Says) -> dict:
        """Take away a sign that does not hang there. One that does is said to be taken down."""
        return change(author, lambda conn: netsigns.drop_sign(conn, author, str(network_id), str(sign_id)))

    @app.post(f"{V1}/{{network_id}}/up")
    def up(network_id: UUID, body: Up, author: Says) -> dict:
        """Say that signs that were ordered are up, or not after all."""
        with write.connection() as conn:
            return {"signs": undo.kept_as_made(conn, author, lambda: netsigns.mark_up(conn, author, str(network_id), [str(i) for i in body.signs], body.up))}

    @app.post(f"{V1}/{{network_id}}/orders", status_code=201)
    def order(network_id: UUID, body: Note, author: Says) -> dict:
        """Take out an order for the signs that are marked to be made. What they say is kept, and it is not taken back. The
        list for whoever makes them is that of every order: `/api/v1/signs/orders/{id}.xlsx`."""
        with write.connection() as conn:
            return netsigns.take_out_order(conn, author, str(network_id), hungsigns.of_network(conn, str(network_id))["sites"], body.note)

    @app.patch(f"{V1}/{{network_id}}")
    def shown(network_id: UUID, body: Shown, author: Says) -> dict:
        """How the network's signs say how far it is."""
        return change(author, lambda conn: netsigns.set_shown(conn, author, str(network_id), tenths=body.tenths, factor=body.factor))
