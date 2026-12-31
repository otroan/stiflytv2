"""Who looks after a route and who to ask there, over HTTP (`stiflyt2.ops.contacts`): the associations for everybody
signed in, the people in them for one with the feature `contacts`."""
from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field

from stiflyt2.api import auth, kept
from stiflyt2.ops import contacts

V1 = "/api/v1/contacts"
May = Annotated[auth.Author, Depends(auth.may("contacts"))]


class Contact(BaseModel):
    association: str = Field(max_length=120, description="One of DNT's associations, as `associations` names it")
    area: str | None = Field(None, pattern="^[A-Za-z]{3}$", description="Only for this area; null: for all of the association")
    name: str = Field(min_length=1, max_length=120)
    email: str | None = Field(None, max_length=200)
    phone: str | None = Field(None, max_length=30)
    note: str | None = Field(None, max_length=300, description="What they see to, as: marking, Snåsa")


def register(app: FastAPI, read: ConnectionPool, write: ConnectionPool) -> None:
    @app.get("/api/v1/associations")
    def directory() -> dict:
        """DNT's associations, each with its page on dnt.no and the e-mail address it has for everybody, and which of
        them each maintainer's name is, as the routes and Turrutebasen spell them."""
        with read.connection() as conn:
            return kept.answer(conn, "associations", (), lambda: contacts.directory(conn))

    @app.get(V1)
    def listed(_: May) -> dict:
        """The people to ask in the associations, for all of one or for one area."""
        with read.connection() as conn:
            return {"contacts": contacts.listed(conn)}

    @app.post(V1, status_code=201)
    def add(body: Contact, author: May) -> dict:
        """Write down somebody to ask in an association."""
        with write.connection() as conn:
            return contacts.add(conn, author, **body.model_dump())

    @app.put(V1 + "/{contact_id}")
    def change(contact_id: UUID, body: Contact, author: May) -> dict:
        """Say anew what is written down of somebody."""
        with write.connection() as conn:
            return contacts.change(conn, author, str(contact_id), **body.model_dump())

    @app.delete(V1 + "/{contact_id}", status_code=204)
    def remove(contact_id: UUID, author: May) -> None:
        """Take somebody out: nothing of what was written down is kept."""
        with write.connection() as conn:
            contacts.remove(conn, author, str(contact_id))
