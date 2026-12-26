"""Who is let in, as what, and what has been changed, over HTTP: the feature `admin` (ADR-005).

The page is /admin. Since M8 (2026-12-26) it changes who is let in too, each change through a function of the
database's owner that checks the one asking (`stiflyt2.admin`); what the roles are a bundle of and how a feature
stands as a whole are changed from the command line (`stiflyt2 access`).
"""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request, Response
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field

from stiflyt2 import access, admin, say
from stiflyt2.api import auth, pages

V1 = "/api/v1/admin"
May = Annotated[auth.Author, Depends(auth.may("admin"))]
Email = Annotated[str, Path(min_length=3, max_length=200)]


class Listed(BaseModel):
    email: str = Field(min_length=3, max_length=200)
    name: str = Field(min_length=1, max_length=120)
    role: str = Field(min_length=1, max_length=60)


class Changed(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    role: str | None = Field(None, min_length=1, max_length=60)


class Given(BaseModel):
    given: bool | None = Field(description="true: given whatever the role says; false: denied; null: as the role says")


class Limited(BaseModel):
    areas: Annotated[list[Annotated[str, Field(max_length=3)]], Field(max_length=60)] = []
    maintainers: Annotated[list[Annotated[str, Field(max_length=120)]], Field(max_length=20)] = []


def register(app: FastAPI, read: ConnectionPool, write: ConnectionPool) -> None:
    def changing(request: Request, act) -> dict:
        """A change to who is let in, as the one asking (by the address they signed in with); refused in words."""
        try:
            with write.connection() as conn:
                act(conn, auth.person_of(request).email)
        except access.Refused as err:
            raise HTTPException(403, str(err)) from err
        return {"ok": True}

    @app.post(f"{V1}/people", status_code=201)
    def add(body: Listed, request: Request, _: May) -> dict:
        """List a person: the address they sign in with, the name their changes are recorded under, their role."""
        return changing(request, lambda conn, me: admin.put_person(conn, me, body.email, body.name, body.role))

    @app.patch(f"{V1}/people/{{email}}")
    def change(email: Email, body: Changed, request: Request, _: May) -> dict:
        """Another name or role for a person listed."""
        with read.connection() as conn:
            now = next((p for p in access.people(conn) if p["email"] == email.strip().lower()), None)
        if not now:
            raise HTTPException(404, say.tx("{0} is not listed", email))
        return changing(request, lambda conn, me: admin.put_person(conn, me, email, body.name or now["name"], body.role or now["role"]))

    @app.delete(f"{V1}/people/{{email}}")
    def take_off(email: Email, request: Request, _: May) -> dict:
        """Take a person off the list, and their tokens with them."""
        return changing(request, lambda conn, me: admin.remove_person(conn, me, email))

    @app.put(f"{V1}/people/{{email}}/features/{{feature}}")
    def give(email: Email, feature: Annotated[str, Path(max_length=40)], body: Given, request: Request, _: May) -> dict:
        """Give a person a feature whatever their role says, deny it them, or leave it to their role (null)."""
        return changing(request, lambda conn, me: admin.set_feature(conn, me, email, feature, body.given))

    @app.put(f"{V1}/people/{{email}}/limit")
    def limit(email: Email, body: Limited, request: Request, _: May) -> dict:
        """What a person may change, limited to areas and to associations' routes; both empty, no limit."""
        return changing(request, lambda conn, me: admin.set_limit(conn, me, email, body.areas, body.maintainers))

    @app.get(f"{V1}/access-changes")
    def access_changes(_: May) -> list[dict]:
        """The latest changes to who is let in made from the page, newest first."""
        with read.connection() as conn:
            return admin.access_changes(conn)

    @app.get("/admin", include_in_schema=False)
    def page(request: Request) -> Response:
        """The page: who is let in, as what, and what has been changed. It asks the server for each part, which
        answers only one who has the feature."""
        return pages.page(request, "admin.html")         # one page: its words are put into the language chosen as it loads

    @app.get(V1)
    def people(_: May) -> dict:
        """Everybody let in, with their role, what they may use and change, when they were last here and how much
        they have changed; the roles and what each is a bundle of; the features and how each stands."""
        with read.connection() as conn:
            return admin.people(conn)

    @app.get(f"{V1}/changes")
    def changes(_: May, days: Annotated[int, Query(ge=1, le=365)] = admin.CHANGES_DAYS) -> list[dict]:
        """What has been changed, a person and a day at a time, newest first."""
        with read.connection() as conn:
            return admin.changes(conn, days)

    @app.get(f"{V1}/nightly")
    def nightly(_: May) -> dict:
        """The nightly jobs: when the sources were last checked and a copy last written, what to warn of, and each
        source as last checked."""
        with read.connection() as conn:
            return admin.nightly(conn)

    @app.get(f"{V1}/kartverket")
    def kartverket(_: May) -> dict:
        """What Kartverket is to be asked to change in Turrutebasen, in sum, of the summer's and the winter's
        routes. Worked out at most once an hour: the first asking takes about a minute."""
        with read.connection() as conn:
            return admin.kartverket(conn)

    @app.get(f"{V1}/storage")
    def storage(_: May) -> dict:
        """The disk, the database and the files: on the disk and in the bucket."""
        with read.connection() as conn:
            return admin.storage(conn)

    @app.get(f"{V1}/reported")
    def reported(_: May, everything: bool = False) -> list[dict]:
        """What people and assistants have said is wrong or missing in the tool; unless `everything`, only what
        nobody has looked at yet."""
        with read.connection() as conn:
            return admin.reported(conn, everything)
