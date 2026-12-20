"""DNT's trail base for others, over HTTP: the feature `trailbase` (ADR-005). The files made every night, to fetch.

For agreed users at first, each with a token of their own and the feature given them; open to everybody when the
feature is said to be for all.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Path
from fastapi.responses import FileResponse, RedirectResponse, Response

from stiflyt2 import trailbase
from stiflyt2.api import auth
from stiflyt2.config import settings

V1 = "/api/v1/trailbase"
May = Annotated[auth.Author, Depends(auth.may("trailbase"))]
KINDS = {".gpkg": "application/geopackage+sqlite3", ".gz": "application/gzip", ".json": "application/json"}


def register(app: FastAPI) -> None:
    @app.get(V1)
    def days(_: May) -> dict:
        """The days there are files of, newest first: what is in each (counts per layer), the files with their sizes
        and SHA-256, the licence and what to credit. `latest` is the newest."""
        found = trailbase.available(settings.trailbase_dir)
        return {"latest": found[0] if found else None, "days": found,
                "files": [f"{V1}/latest/{trailbase.NAME}.gpkg", f"{V1}/latest/{trailbase.NAME}.sql.gz"]}

    @app.get(V1 + "/{day}/{name}")
    def one(_: May, day: Annotated[str, Path(max_length=10)], name: Annotated[str, Path(max_length=40)]) -> Response:
        """A file of a day, or of `latest`: the GeoPackage, the SQL for PostGIS (gzipped: it makes the schema
        `dnt_trailbase`), what is in them (about.json), or their checksums (SHA256SUMS)."""
        path = trailbase.file(settings.trailbase_dir, day, name)
        if path is None:
            # An older day is in the bucket: a link straight there, for a few minutes.
            there = trailbase.link(settings.trailbase_dir, day, name)
            if there is None:
                raise HTTPException(404, "no such file")
            return RedirectResponse(there, status_code=307)
        real = path.resolve()
        saved = f"{trailbase.NAME}-{real.parent.name}{''.join(path.suffixes)}" if name in trailbase.LARGE else path.name
        return FileResponse(real, media_type=KINDS.get(path.suffix, "text/plain"), filename=saved)
