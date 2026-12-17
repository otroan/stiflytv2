"""Administrative units (Kartverket): the municipalities and the counties, nationwide.

CC BY 4.0. Two datasets, one source each, both ordered from the Geonorge
download API as FileGDB in EPSG:25833. Verified 2026-12-17:
- Kommuner: 357 municipalities in the layer `kommune`, one row each, with
  kommunenummer, kommunenavn (the official name, in every language it has:
  "Loabák - Lavangen") and samiskforvaltningsomrade (1 where the municipality is
  in the Sami language administrative area). `lokalid` is unique.
- Fylker: 15 counties in the layer `fylke`, with fylkesnummer and fylkesnavn
  ("Innlandet - Sisdajve"). A municipality's county is the first two digits of
  its number.
- The boundary lines (`grense`) and the names by language
  (`administrativenhetnavn`) are not stored. They remain in the kept file.
- The datasets are made anew once a year, at New Year, when municipalities and
  counties change.
- datauttaksdato changes on every delivery and is excluded from the hash.
"""
from __future__ import annotations

from pathlib import Path

import psycopg

from stiflyt2.config import settings
from stiflyt2.importer import core, fgdb

SCOPE = "NO"
_DROP = "- 'ogc_fid' - 'geom' - 'datauttaksdato' - 'shape_length' - 'shape_area'"

KOMMUNER = "kommuner"
KOMMUNER_UUID = "041f1e6e-bdbc-4091-b48f-8a5990f3cc5b"
FYLKER = "fylker"
FYLKER_UUID = "6093c8a8-fa80-11e6-bc64-92361f002671"

KOMMUNER_SPECS = [core.LayerSpec("kommune", "adm_kommune", "s.lokalid", f"to_jsonb(s) {_DROP}", min_rows=300)]
FYLKER_SPECS = [core.LayerSpec("fylke", "adm_fylke", "s.lokalid", f"to_jsonb(s) {_DROP}", min_rows=10)]


def _register(conn, key: str, name: str, uuid: str) -> None:
    core.register_source(conn, key, name, "CC BY 4.0", "© Kartverket", "allowed",
                         f"https://kartkatalog.geonorge.no/metadata/{uuid}")


def kommuner(file: Path | None = None) -> core.Result:
    """The municipalities of Norway."""
    with psycopg.connect(settings.import_dsn) as conn:
        _register(conn, KOMMUNER, "Administrative enheter kommuner", KOMMUNER_UUID)
    return fgdb.run(key=KOMMUNER, uuid=KOMMUNER_UUID, scope=SCOPE, transform="kommuner-1",
                    layers=[("kommune", "adm_kommune", True)], specs=KOMMUNER_SPECS, file=file)


def fylker(file: Path | None = None) -> core.Result:
    """The counties of Norway."""
    with psycopg.connect(settings.import_dsn) as conn:
        _register(conn, FYLKER, "Administrative enheter fylker", FYLKER_UUID)
    return fgdb.run(key=FYLKER, uuid=FYLKER_UUID, scope=SCOPE, transform="fylker-1",
                    layers=[("fylke", "adm_fylke", True)], specs=FYLKER_SPECS, file=file)
