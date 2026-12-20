"""Naturbase (Miljødirektoratet): the protected areas, and the wild reindeer areas, nationwide.

NLOD 2.0. Two datasets, one source each. Miljødirektoratet's own download API
for Geonorge refuses requests from here (403), so the national FileGDB in
EPSG:25833 is fetched from the file store its Atom feeds point to, which
gives size and Last-Modified. Verified 2026-12-17:
- Naturvernområder: 3,514 areas in the layer `Naturvernområde`, one row each
  (`identifikasjon_lokalId`, VV00001869, is unique). Each has its official name
  ("Jotunheimen nasjonalpark"), its form of protection, who manages it
  (`forvaltningsmyndighet`, "Nasjonalparkstyret for Jotunheimen og Utladalen",
  and of what kind: nasjonalparkstyre, verneområdestyre, statsforvalter,
  kommune), the address of its regulation at Lovdata and of its fact sheet in
  Naturbase. The address of who manages it is empty everywhere.
- Villreinområder: 1,324 areas in the layer `villrein_omr`, one row each. 24 are
  whole living areas (`funksjon` leveområde, "Hardangervidda - Leveområde"), each
  with its wild reindeer board (`villreinnemd`); the rest are what parts of them
  are for, and when: calving, grazing by season, and the passages the herds
  migrate through.
- The boundary lines and points of the protected areas are not stored. They
  remain in the kept file.
- datauttaksdato is excluded from the hash, and so is `uuid`: the file is made
  anew each day, and every row gets a new one (verified 2026-12-20: the same area
  had another uuid the next day, and nothing else had changed, so every night
  every area was taken to have changed and the delivery was refused).
"""
from __future__ import annotations

from pathlib import Path

import psycopg

from stiflyt2.config import settings
from stiflyt2.importer import core, fgdb

SCOPE = "NO"
STORE = "https://pgisnedlasting.blob.core.windows.net/data/nedlasting"
_DROP = "- 'ogc_fid' - 'geom' - 'datauttaksdato' - 'uuid' - 'shape_length' - 'shape_area'"

VERN = "vern"
VERN_UUID = "5857ec0a-8d2c-4cd8-baa2-0dc54ae213b4"
VERN_URL = f"{STORE}/vern/FILEGDB/25833/vern_0000_norge_25833_FILEGDB.zip"
VILLREIN = "villrein"
VILLREIN_UUID = "fc59e9a4-59df-4eb3-978a-1c173b84bf4e"
VILLREIN_URL = f"{STORE}/villrein/FILEGDB/25833/villrein_0000_norge_25833_FILEGDB.zip"

VERN_SPECS = [core.LayerSpec("omrade", "nb_vern", "s.identifikasjon_lokalid", f"to_jsonb(s) {_DROP}", min_rows=3000)]
VILLREIN_SPECS = [core.LayerSpec("omrade", "nb_villrein", "s.identifikasjon_lokalid", f"to_jsonb(s) {_DROP}",
                                 min_rows=1000)]


def _register(conn, key: str, name: str, uuid: str) -> None:
    core.register_source(conn, key, name, "NLOD 2.0", "© Miljødirektoratet", "allowed",
                         f"https://kartkatalog.geonorge.no/metadata/{uuid}")


def vern(file: Path | None = None) -> core.Result:
    """The protected areas of Norway: national parks, landscape protection areas, nature reserves and the rest."""
    with psycopg.connect(settings.import_dsn) as conn:
        _register(conn, VERN, "Naturvernområder", VERN_UUID)
    return fgdb.run(key=VERN, uuid=VERN_UUID, scope=SCOPE, transform="vern-2",
                    layers=[("Naturvernområde", "nb_vern", True)], specs=VERN_SPECS, file=file, url=VERN_URL)


def villrein(file: Path | None = None) -> core.Result:
    """The wild reindeer areas of Norway, and what their parts are for."""
    with psycopg.connect(settings.import_dsn) as conn:
        _register(conn, VILLREIN, "Villreinområder", VILLREIN_UUID)
    return fgdb.run(key=VILLREIN, uuid=VILLREIN_UUID, scope=SCOPE, transform="villrein-2",
                    layers=[("villrein_omr", "nb_villrein", True)], specs=VILLREIN_SPECS, file=file,
                    url=VILLREIN_URL)
