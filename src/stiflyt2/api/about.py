"""About Stiflyt: what is running (its version and build, the packages it runs on, the database), who made it, and
the sources the map is made from, with their licences. For one who is signed in: the versions say what a person
would need to report a fault, and nothing that is not known to everybody who has the code."""
from __future__ import annotations

import json
import platform
import re
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path

from fastapi import FastAPI

from stiflyt2.config import settings
from stiflyt2.index import query

V1 = "/api/v1"
STATIC = Path(__file__).parent / "static"
# Written when the code is copied to the server (`deploy/stamp.sh`): the commit it is, and when. Not in git.
BUILD = Path(__file__).parents[1] / "build.json"
SOURCE = "https://github.com/otroan/stiflytv2"
STARTED = datetime.now(UTC)

# The sources the map is made from, as the importer registers them (`stiflyt2.importer.adapters`), and those
# asked as they are needed. The index keys name those that are kept here.
SOURCES = [
    {"index": "turrutebasen", "name": "Turrutebasen", "by": "Kartverket", "licence": "CC BY 4.0",
     "what": "the hiking routes as Kartverket has them"},
    {"index": "fkb_wfs", "name": "Traktorveg og sti (FKB)", "by": "Kartverket", "licence": "CC BY 4.0",
     "what": "the mapped paths"},
    {"index": "vegnett", "name": "NVDB Vegnett Pluss", "by": "Kartverket", "licence": "CC BY 4.0",
     "what": "the roads"},
    {"index": "stedsnavn", "name": "Stedsnavn (SSR)", "by": "Kartverket", "licence": "CC BY 4.0",
     "what": "the place names"},
    {"index": "teig", "name": "Matrikkelen, eiendomskart teig", "by": "Kartverket", "licence": "CC BY 4.0",
     "what": "the properties"},
    {"index": "kulturminner", "name": "Kulturminner (Askeladden)", "by": "Riksantikvaren", "licence": "NLOD",
     "what": "the heritage sites"},
    {"index": "osm", "name": "OpenStreetMap", "by": "OpenStreetMap contributors", "licence": "ODbL 1.0",
     "what": "paths between routes, for planning a walk; never traced"},
    {"index": None, "name": "Topografisk norgeskart", "by": "Kartverket", "licence": "CC BY 4.0",
     "what": "the map underneath"},
    {"index": None, "name": "Høydedata (punkt)", "by": "Kartverket", "licence": "CC BY 4.0",
     "what": "heights along the routes"},
]
# Libraries the pages load in the browser, as their addresses say: name@version from a CDN, or name-version among
# the tool's own files (static/vendor/).
_LOADED = re.compile(r"(?:unpkg\.com|cdn\.jsdelivr\.net/npm)/((?:@[\w.-]+/)?[\w.-]+)@([\w.-]+)"
                     r"|/static/vendor/([\w.-]+?)-(\d+\.[\w.-]*)/")      # a library's version; not a font's own number


def _packages() -> list[dict]:
    """Every Python package installed beside Stiflyt, each once, with whether Stiflyt asks for it itself."""
    try:
        asked = {re.split(r"[\s\[<>=;!~(]", r, maxsplit=1)[0].lower().replace("_", "-")
                 for r in metadata.distribution("stiflyt2").requires or [] if "extra ==" not in r}
    except metadata.PackageNotFoundError:
        asked = set()
    found: dict[str, dict] = {}
    for d in metadata.distributions():
        name = d.metadata["Name"]
        if not name or name.lower() == "stiflyt2":
            continue
        key = name.lower().replace("_", "-")
        found.setdefault(key, {"name": name, "version": d.version, "direct": key in asked})
    return sorted(found.values(), key=lambda p: (not p["direct"], p["name"].lower()))


def _in_the_browser() -> list[dict]:
    seen: dict[str, str] = {}
    for page in sorted(STATIC.rglob("*.html")):
        for name, version, here, here_version in _LOADED.findall(page.read_text(encoding="utf-8")):
            seen.setdefault(name or here, version or here_version)
    return [{"name": n, "version": v} for n, v in sorted(seen.items())]


def _build() -> dict | None:
    try:
        return json.loads(BUILD.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def facts(conn) -> dict:
    """What is running and what it is made of: see the module."""
    try:
        version = metadata.version("stiflyt2")
    except metadata.PackageNotFoundError:
        version = None
    # Each as its version alone: PROJ says where its files are too, PostgreSQL what it was built on.
    database = {k: (v or "").split()[0].split("-")[0] for k, v in zip(("postgresql", "postgis", "geos", "proj"), conn.execute(
        """SELECT current_setting('server_version'), postgis_lib_version(), postgis_geos_version(),
                  postgis_proj_version()""").fetchone(), strict=True)}
    built = {s["source"]: s["built_at"] for s in query.index_state(conn)}
    return {
        "name": "Stiflyt v2", "version": version, "build": _build(), "running_since": STARTED.isoformat(),
        "made_by": settings.about_made_by or None, "made_with": "Claude Code (Anthropic)",
        "licence": "Apache-2.0", "source": SOURCE,
        "python": platform.python_version(), "packages": _packages(), "in_the_browser": _in_the_browser(),
        "database": database,
        "sources": [{**{k: v for k, v in s.items() if k != "index"}, "built_at": built.get(s["index"])}
                    for s in SOURCES],
    }


def install(app: FastAPI, pool) -> None:
    @app.get(f"{V1}/about")
    def about() -> dict:
        """What is running: its version and build, the packages it runs on, the database, who made it, and the
        sources the map is made from with their licences."""
        with pool.connection() as conn:
            return facts(conn)
