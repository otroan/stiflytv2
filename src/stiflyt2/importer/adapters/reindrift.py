"""Reindrift (Landbruksdirektoratet, served by NIBIO): where reindeer are herded, nationwide.

NLOD. One source with two layers, each fetched whole from its WFS as one GML
response in EPSG:25833. The national files NIBIO offers have the district's
code and not its name, so the WFS is used. Verified 2026-12-17:
- Reinbeitedistrikt: the districts of the Sami reindeer herding area, 3,920
  pieces of 82 districts (`distkode`, UX), each piece with the district's name
  (`distriktnavn`, "Gåebrien / Riast/ Hylling") and its number and name as a
  label ("2-Gåebrien / Riast/ Hylling"). One piece has status 0, the rest 1.
- Konsesjonsområde: the areas outside the Sami reindeer herding area where
  reindeer are herded by a licence, 55 pieces of 8 holders
  (`beitebrukerid`, ØB; `distriktnavn`, "Vågå Tamreinlag AS"): the tame
  reindeer companies of Vågå, Lom, Filefjell, Fram, Hardanger og Voss, Rendal
  and Trollheimen, and one more.
- A response says how many features there are (numberMatched) and how many it
  holds (numberReturned): a response that does not hold them all is refused.
- The root element states when the response was made: left out of the
  checksum, so unchanged data is the same delivery.
- The responses have no schema beside them, so everything is loaded as text, as
  for the road network.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

import httpx
import psycopg

from stiflyt2.config import settings
from stiflyt2.importer import core

KEY = "reindrift"
SCOPE = "NO"
TRANSFORM = "reindrift-1"
WFS = "https://wfs02.nibio.no/cgi-bin/rein"
# layer as stored, the service, its feature type, the staging table, the id, and the fewest it may have
LAYERS = [("distrikt", "reinbeitedistrikt", "reinbeitedistrikt", "rein_distrikt", 3000),
          ("konsesjon", "reinkonsesjonsomrade", "Reinkonsesjonsomrade", "rein_konsesjon", 30)]
LOAD = ["-oo", "DOWNLOAD_SCHEMA=NO", "-fieldTypeToString", "All"]
SPECS = [core.LayerSpec(layer, table, "s.lokalid", "to_jsonb(s) - 'ogc_fid' - 'geom' - 'gml_id'", min_rows=least)
         for layer, _, _, table, least in LAYERS]
HEAD = 4000
_TIMESTAMP = re.compile(rb'\s+timeStamp="[^"]*"')
_COUNTS = re.compile(rb'numberMatched="(\d+)"\s+numberReturned="(\d+)"')


def _fetch(client: httpx.Client, service: str, feature_type: str, dest: Path) -> int:
    """One layer, whole, as a GML file. Returns how many features it holds."""
    try:
        r = client.get(f"{WFS}/{service}", params={
            "service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": feature_type,
            "srsName": "EPSG:25833"})
    except httpx.HTTPError as e:
        raise core.NotReached(f"{service}: {type(e).__name__}") from e
    if r.status_code >= 500:
        raise core.NotReached(f"{service}: HTTP {r.status_code}")
    r.raise_for_status()
    counts = _COUNTS.search(r.content[:HEAD])
    if not counts:
        raise core.ImportRejected(f"{service}: the response does not say how many features it holds: "
                                  f"{r.content[:300]!r}")
    matched, returned = (int(n) for n in counts.groups())
    if matched != returned:
        raise core.ImportRejected(f"{service}: the response holds {returned} of {matched} features")
    dest.write_bytes(r.content)
    return returned


def checksum(files: list[Path]) -> str:
    """Checksum of a delivery: its responses in order, without the time each was made."""
    h = hashlib.sha256()
    for f in files:
        body = f.read_bytes()
        h.update(hashlib.sha256(_TIMESTAMP.sub(b"", body[:HEAD], count=1) + body[HEAD:]).digest())
    return h.hexdigest()


def run() -> core.Result:
    """The reindeer districts and the licensed areas, as they are now."""
    with psycopg.connect(settings.import_dsn) as conn:
        core.register_source(conn, KEY, "Reindrift (reinbeitedistrikt, konsesjonsområde)", "NLOD",
                             "© Landbruksdirektoratet", "allowed",
                             "https://kartkatalog.geonorge.no/metadata/6bfec384-92cf-44d3-863b-0187afa06658")
    work = settings.data_dir / KEY / "incoming"
    work.mkdir(parents=True, exist_ok=True)
    files, counts = [], {}
    with httpx.Client(headers={"User-Agent": settings.user_agent}, timeout=httpx.Timeout(60.0, read=600.0)) as client:
        for layer, service, feature_type, _, _ in LAYERS:
            f = work / f"{service}.gml"
            counts[layer] = _fetch(client, service, feature_type, f)
            files.append(f)
    digest = checksum(files)
    existing = core.find_snapshot(KEY, SCOPE, digest, TRANSFORM)
    if existing:
        return core.reuse(KEY, SCOPE, existing)
    keep = settings.data_dir / KEY / digest[:16]
    keep.mkdir(parents=True, exist_ok=True)
    for f in files:
        f.replace(keep / f.name)
    try:
        for (_, service, feature_type, table, _), f in zip(LAYERS, files, strict=True):
            core.ogr_load(keep / f.name, feature_type, table, extra=LOAD)
        return core.ingest(core.Delivery(
            source_key=KEY, scope=SCOPE, checksum=digest, artifact_path=keep, transform_version=TRANSFORM,
            layers=SPECS, manifest={"url": WFS, "files": [f.name for f in files], "features": counts,
                                    "format": "GML", "source_crs": 25833}))
    finally:
        core.drop_staging([table for _, _, _, table, _ in LAYERS])
