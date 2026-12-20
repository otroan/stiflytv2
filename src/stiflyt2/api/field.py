"""The field page over HTTP: the page, what makes it an app on a phone, and its service worker (`stiflyt2.field`).

The page is behind sign-in, as every page is. What a phone fetches to put the page on its home screen, and the
service worker, are not: a phone asks for some of them without the sign-in (a manifest is fetched without
cookies), and they hold nothing but how the page looks and is kept.

The service worker is made here from `static/felt/sw.js`: it is given the files the page is made of and a version
worked out from their contents. When one of them changes, the worker is another, and a phone that opens the page
takes the new files in one go, never a page of one day with a script of another.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import Depends, FastAPI, HTTPException
from fastapi import Path as InPath
from fastapi.responses import FileResponse, JSONResponse, Response
from psycopg_pool import ConnectionPool

from stiflyt2 import basemap, field
from stiflyt2.api import auth
from stiflyt2.domain.area_names import name as area_name
from stiflyt2.say import tx

STATIC = Path(__file__).parent / "static"
VENDOR = "/static/vendor/maplibre-gl-4.7.1"      # the map library, served from here (it came from unpkg until 2026-12-20)
PAGE, MANIFEST, WORKER, ICONS = field.PAGE, field.MANIFEST, field.WORKER, field.ICONS
# What the page is made of: kept on the phone, and what its version is worked out from.
FILES = ("felt/felt.html", "felt/felt.js", "felt/felt.css", "common.js", "basemap.js", "lang/nb.js", "felt/sw.js")
SHELL = [PAGE, "/static/felt/felt.js", "/static/felt/felt.css", "/static/common.js", "/static/basemap.js",
         "/static/lang/nb.js", MANIFEST, *(f"/static/felt/{i}" for i in ICONS)]
MAPLIBRE = [f"{VENDOR}/maplibre-gl.js", f"{VENDOR}/maplibre-gl.css"]
FRESH = {"Cache-Control": "no-cache"}
May = Annotated[str, Depends(auth.may("field"))]


def version() -> str:
    """The version of the page: from what its files say, so that it changes when one of them does."""
    made = hashlib.sha256()
    for name in FILES:
        made.update((STATIC / name).read_bytes())
    return made.hexdigest()[:12]


def worker() -> str:
    """The service worker, told what to keep and its version."""
    return ((STATIC / "felt" / "sw.js").read_text()
            .replace("__VERSION__", version())
            .replace("__SHELL__", json.dumps(SHELL + MAPLIBRE))
            .replace("__TILES__", str(field.MAP_TILES)))


def manifest() -> dict:
    return {
        "id": PAGE, "start_url": PAGE, "scope": "/", "display": "standalone",
        "name": tx("Stiflyt in the field"), "short_name": "Stiflyt",
        "description": tx("The map where you stand, and issues and photos sent when there is a connection"),
        "background_color": "#f1f4f6", "theme_color": "#c8161d",
        "icons": [{"src": "/static/felt/icon-192.png", "sizes": "192x192", "type": "image/png"},
                  {"src": "/static/felt/icon-512.png", "sizes": "512x512", "type": "image/png"},
                  {"src": "/static/felt/icon-maskable-512.png", "sizes": "512x512", "type": "image/png",
                   "purpose": "maskable"}],
    }


def register(app: FastAPI, read: ConnectionPool) -> None:
    @app.get(PAGE, include_in_schema=False)
    def page() -> FileResponse:
        """The field page: the map where one stands, for a phone."""
        return FileResponse(STATIC / "felt" / "felt.html", headers=FRESH)

    @app.get(MANIFEST, include_in_schema=False)
    def described() -> JSONResponse:
        """What a phone needs to put the field page on its home screen."""
        return JSONResponse(manifest(), media_type="application/manifest+json", headers=FRESH)

    @app.get(WORKER, include_in_schema=False)
    def kept() -> Response:
        """The service worker that keeps the field page, the routes and the map seen on the phone."""
        return Response(worker(), media_type="text/javascript", headers=FRESH)

    @app.get("/api/v1/basemap/{layer}/{z}/{x}/{y}.png", include_in_schema=False)
    def map_tile(_: May, layer: Annotated[str, InPath(max_length=20)], z: int, x: int, y: int) -> FileResponse:
        """A tile of Kartverket's map, kept here for the field page (`stiflyt2.basemap`)."""
        try:
            here = basemap.tile(layer, z, x, y)
        except basemap.NotFound as e:
            raise HTTPException(404, tx("no such map tile")) from e
        except httpx.HTTPError as e:
            raise HTTPException(502, tx("Kartverket's map could not be reached")) from e
        return FileResponse(here, media_type="image/png", headers={"Cache-Control": "private, max-age=604800"})

    @app.get("/api/v1/basemap/{layer}/{z}/{x}/{y}.webp", include_in_schema=False)
    def map_tile_webp(_: May, layer: Annotated[str, InPath(max_length=20)], z: int, x: int, y: int) -> FileResponse:
        """A tile of Kartverket's map as WebP, a fifth of the PNG's size: what the field page takes."""
        try:
            here = basemap.webp(layer, z, x, y)
        except basemap.NotFound as e:
            raise HTTPException(404, tx("no such map tile")) from e
        except httpx.HTTPError as e:
            raise HTTPException(502, tx("Kartverket's map could not be reached")) from e
        return FileResponse(here, media_type="image/webp", headers={"Cache-Control": "private, max-age=604800"})

    @app.get("/api/v1/basemap/areas/{area}")
    def area_map(_: May, area: Annotated[str, InPath(pattern="^[A-Za-z]{3}$")], brief: bool = False) -> dict:
        """An area's map for a phone to take along: its tiles as [z, x, y], coarse to fine, and about how much they
        weigh. Every tile of the coarser levels over the area, and of the finer ones those near its routes. Brief: how
        much, without the tiles."""
        with read.connection() as conn:
            conn.execute(f"SET LOCAL statement_timeout = {60_000}")
            tiles = basemap.area_tiles(conn, area)
        return {"area": area.lower(), "name": area_name(area), "layer": "topo",
                "url": "/api/v1/basemap/topo/{z}/{x}/{y}.webp", **basemap.weight("topo", tiles),
                **({} if brief else {"list": [list(t) for t in tiles]})}
