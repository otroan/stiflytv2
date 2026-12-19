"""Who is let in, as what, and what has been changed, over HTTP: the feature `admin` (ADR-005). It only looks.

The page is /admin. Who is listed, the roles and the features are changed from the command line (`stiflyt2 access`).
"""
from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Query
from fastapi.responses import FileResponse
from psycopg_pool import ConnectionPool

from stiflyt2 import admin, say
from stiflyt2.api import auth

V1 = "/api/v1/admin"
STATIC = Path(__file__).parent / "static"
May = Annotated[auth.Author, Depends(auth.may("admin"))]


def register(app: FastAPI, read: ConnectionPool) -> None:
    @app.get("/admin", include_in_schema=False)
    def page() -> FileResponse:
        """The page: who is let in, as what, and what has been changed. It asks the server for each part, which
        answers only one who has the feature."""
        return FileResponse(STATIC / ("admin.nb.html" if say.language() == "nb" else "admin.html"),
                            headers={"Cache-Control": "no-cache"})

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

    @app.get(f"{V1}/reported")
    def reported(_: May, everything: bool = False) -> list[dict]:
        """What people and assistants have said is wrong or missing in the tool; unless `everything`, only what
        nobody has looked at yet."""
        with read.connection() as conn:
            return admin.reported(conn, everything)
