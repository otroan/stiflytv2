"""The field page: what makes it an app on a phone is reached without signing in, the page and its map are not; the
service worker knows the page's files and its version; a map tile is fetched from Kartverket once and kept; and an
area's map is every tile over it at the coarse levels and those near its routes at the fine ones."""
import re

import httpx
import psycopg
import pytest
from conftest import TEST_DB, role_dsn, scripts_of
from fastapi.testclient import TestClient

from stiflyt2 import access, basemap, field
from stiflyt2.api import auth
from stiflyt2.api import field as field_api
from stiflyt2.api.app import create_app
from stiflyt2.config import settings
from stiflyt2.domain import routes

V1 = "/api/v1"
KARI = "kari@example.org"
def _png() -> bytes:
    """A tile as Kartverket's are: 256 pixels square, PNG."""
    import io

    from PIL import Image, ImageDraw

    im = Image.new("RGB", (256, 256), (236, 232, 220))
    ImageDraw.Draw(im).line([(0, 40), (256, 200)], fill=(200, 120, 60), width=2)
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


PNG = _png()


@pytest.fixture
def owner(loaded):
    with psycopg.connect(dbname=TEST_DB, autocommit=True) as conn:
        conn.execute("SET ROLE stiflyt2_owner")
        yield conn
        conn.execute("DELETE FROM access.person WHERE email LIKE '%@example.org'")


@pytest.fixture
def signed(owner, monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "client-id")
    monkeypatch.setattr(settings, "google_client_secret", "client-secret")
    monkeypatch.setattr(settings, "session_secret", "a secret for the tests only")
    monkeypatch.setattr(settings, "public_url", "https://testserver")
    monkeypatch.setattr(auth, "REMEMBER_S", 0)
    with TestClient(create_app(), base_url="https://testserver", follow_redirects=False) as client:
        yield client


class Kartverket:
    """Stands in for Kartverket's map: a tile for every address, and a count of what was asked."""

    def __init__(self, status=200):
        self.asked, self.status = [], status

    def get(self, url):
        self.asked.append(url)
        if self.status != 200:
            raise httpx.ConnectError("no answer")
        return httpx.Response(200, content=PNG, request=httpx.Request("GET", url))


def test_what_makes_the_page_an_app_is_reached_without_signing_in_and_the_page_and_the_map_are_not(signed, owner, tmp_path, monkeypatch):
    browser = {"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}
    page = signed.get("/felt", headers=browser)
    assert (page.status_code, page.headers["location"]) == (302, f"{V1}/auth/login?next=/felt")
    assert signed.get("/static/felt/felt.js").status_code != 200
    assert signed.get(f"{V1}/basemap/topo/12/2170/1150.png").status_code == 401
    told = signed.get("/felt.webmanifest")
    assert told.status_code == 200 and told.headers["content-type"].startswith("application/manifest+json")
    made = told.json()
    assert (made["start_url"], made["scope"], made["display"], made["short_name"]) == ("/felt", "/", "standalone", "Stiflyt")
    assert {i["sizes"] for i in made["icons"]} == {"192x192", "512x512"} and any(i.get("purpose") == "maskable" for i in made["icons"])
    for icon in field.ICONS:
        got = signed.get(f"/static/felt/{icon}")
        assert got.status_code == 200 and got.content.startswith(b"\x89PNG"), icon
    worker = signed.get("/felt-sw.js")
    assert worker.status_code == 200 and "javascript" in worker.headers["content-type"] and worker.headers["cache-control"] == "no-cache"
    assert "__" not in re.sub(r"//.*", "", worker.text)            # everything put in
    assert f'"{field_api.version()}"' in worker.text and '"/felt"' in worker.text and '"/static/felt/felt.js"' in worker.text
    assert f"MAP_TILES = {field.MAP_TILES}" in worker.text

    # Signed in, with the feature: the page, and the map from here.
    monkeypatch.setattr(settings, "basemap_dir", tmp_path)
    kartverket = Kartverket()
    monkeypatch.setattr(basemap, "_http", lambda: kartverket)
    access.add(owner, KARI, "Kari Nordmann", "editor", "test")
    hers = {"Authorization": f"Bearer {access.new_token(owner, KARI, 'api', 'for the test')}"}
    assert signed.get(f"{V1}/basemap/topo/12/2170/1150.png", headers=hers).status_code == 403     # not hers yet
    access.grant(owner, KARI, "field", True, "test")
    assert signed.get("/felt", headers=hers).text.count('rel="manifest"') == 1
    assert "field" in signed.get(f"{V1}/auth/me", headers=hers).json()["features"]
    tile = signed.get(f"{V1}/basemap/topo/12/2170/1150.png", headers=hers)
    assert (tile.status_code, tile.content, tile.headers["content-type"]) == (200, PNG, "image/png")
    assert kartverket.asked == ["https://cache.kartverket.no/v1/wmts/1.0.0/topo/default/webmercator/12/1150/2170.png"]
    # Asked again: from the disk, not from Kartverket.
    assert signed.get(f"{V1}/basemap/topo/12/2170/1150.png", headers=hers).content == PNG and len(kartverket.asked) == 1
    assert (tmp_path / "topo/12/2170/1150.png").read_bytes() == PNG
    # To the phone as WebP: made once from the PNG kept, and kept beside it.
    small = signed.get(f"{V1}/basemap/topo/12/2170/1150.webp", headers=hers)
    assert (small.status_code, small.headers["content-type"], small.content[:4], small.content[8:12]) == (200, "image/webp", b"RIFF", b"WEBP")
    assert (tmp_path / "topo/12/2170/1150.webp").read_bytes() == small.content and len(kartverket.asked) == 1
    # How much an area's map is, without the tiles themselves.
    brief = signed.get(f"{V1}/basemap/areas/xyz?brief=true", headers=hers).json()
    assert "list" not in brief and (brief["area"], brief["tiles"], brief["bytes"]) == ("xyz", 0, 0)
    # Off the map, or deeper than is kept: no such tile, and Kartverket is not asked.
    for off in ("topo/12/5000/1150.png", "topo/16/1/1.png", "grey/12/2170/1150.png"):
        assert signed.get(f"{V1}/basemap/{off}", headers=hers).status_code == 404, off
    assert len(kartverket.asked) == 1


def test_a_tile_kept_is_fetched_again_when_it_is_old_and_handed_out_as_it_is_when_kartverket_does_not_answer(tmp_path, monkeypatch):
    import os

    monkeypatch.setattr(settings, "basemap_dir", tmp_path)
    kartverket = Kartverket()
    monkeypatch.setattr(basemap, "_http", lambda: kartverket)
    kept = basemap.tile("topo", 10, 540, 280)
    old = kept.stat().st_mtime - (basemap.FRESH_DAYS + 1) * 86400
    os.utime(kept, (old, old))
    basemap.tile("topo", 10, 540, 280)
    assert len(kartverket.asked) == 2 and kept.stat().st_mtime > old
    os.utime(kept, (old, old))
    monkeypatch.setattr(basemap, "_http", lambda: Kartverket(status=503))
    assert basemap.tile("topo", 10, 540, 280) == kept
    with pytest.raises(httpx.HTTPError):
        basemap.tile("topo", 10, 541, 280)            # nothing kept there


def test_an_areas_map_is_the_coarse_levels_over_it_and_the_fine_ones_along_its_routes(loaded):
    from test_routes import AUTHOR, candidate

    with psycopg.connect(role_dsn("stiflyt2_api")) as conn:
        basemap._listed.clear()
        assert basemap.area_tiles(conn, "xyz") == []
        route = routes.make(conn, candidate(conn, "bre18"), AUTHOR)
        tiles = basemap.area_tiles(conn, "bre")
        levels = {z: [t for t in tiles if t[0] == z] for z in range(basemap.LEAST_Z, basemap.MOST_Z + 1)}
        assert sorted(levels) == list(range(5, 16)) and all(levels.values()) and len(set(tiles)) == len(tiles)
        assert tiles == sorted(tiles, key=lambda t: t[0])                                   # coarse to fine
        # The route, some 15 km, with a kilometre on each side: at the finest level some hundreds of tiles, far
        # fewer than its box would be.
        line = conn.execute("""SELECT ST_XMin(b), ST_YMin(b), ST_XMax(b), ST_YMax(b) FROM (SELECT ST_Transform(ST_Expand(
                                 ST_Envelope(ST_Collect(v.geom)), 5000), 3857) b FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id
                                 JOIN core.edge_revision v ON v.id = e.current_revision_id WHERE l.route_id = %s) x""", (route,)).fetchone()
        cols, rows = basemap._span(15, *line)
        assert 100 < len(levels[15]) < len(cols) * len(rows) / 2
        # Every finest tile lies near the route: within its box.
        assert all(x in cols and y in rows for _, x, y in levels[15])
        # Worked out once an hour: the same list again.
        assert basemap.area_tiles(conn, "BRE") is tiles
        basemap._listed.clear()
        conn.rollback()


def test_the_field_pages_scripts_say_no_name_twice_and_the_worker_keeps_what_the_page_loads(loaded):
    with TestClient(create_app()) as client:
        scripts = scripts_of(client, "/felt")
        assert {"/static/common.js", "/static/basemap.js", "/static/felt/felt.js"} <= set(scripts)
        said: dict[str, str] = {}
        for src, text in scripts.items():
            names = re.findall(r"^(?:async function|function|class)\s+([A-Za-z_$][\w$]*)", text, re.MULTILINE)
            for line in re.findall(r"^(?:const|let|var)\s+.*$", text, re.MULTILINE):
                names += re.findall(r"(?:^(?:const|let|var)\s+|,\s*)([A-Za-z_$][\w$]*)\s*=[^=>]", line)
            for name in names:
                assert name not in said or said[name] == src, f"{name} is declared in {said[name]} and in {src}"
                said[name] = src
        page = client.get("/felt").text
        loads = set(re.findall(r'(?:src|href)="([^"]+\.(?:js|css|png|webmanifest))"', page))
        assert loads <= set(field_api.SHELL + field_api.MAPLIBRE), loads - set(field_api.SHELL + field_api.MAPLIBRE)


def test_how_much_an_areas_map_weighs_goes_by_the_tiles_kept_of_each_level_and_a_guess_for_the_rest(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "basemap_dir", tmp_path)
    tiles = [(15, x, 1) for x in range(30)] + [(12, x, 1) for x in range(4)]
    for _, x, _ in tiles[:20]:                          # twenty of the finest kept, at 1000 bytes each
        here = basemap.path("topo", 15, x, 1)
        here.parent.mkdir(parents=True, exist_ok=True)
        here.write_bytes(b"x" * 1000)
    told = basemap.weight("topo", tiles)
    assert (told["tiles"], told["kept"]) == (34, 20)
    # As WebP: the finest by those kept (a fifth of their PNG), the coarse by the guess (a fifth of a PNG's).
    assert told["bytes"] == round(30 * 1000 * basemap.WEBP_PART + 4 * basemap.GUESS_COARSE * basemap.WEBP_PART)


def test_a_tile_made_webp_is_made_anew_when_its_png_is_fetched_anew(tmp_path, monkeypatch):
    import os

    monkeypatch.setattr(settings, "basemap_dir", tmp_path)
    kartverket = Kartverket()
    monkeypatch.setattr(basemap, "_http", lambda: kartverket)
    made = basemap.webp("topo", 10, 540, 280)
    assert made.suffix == ".webp" and made.read_bytes()[8:12] == b"WEBP"
    first = made.stat().st_mtime_ns
    assert basemap.webp("topo", 10, 540, 280) == made and made.stat().st_mtime_ns == first         # not made again
    png = basemap.path("topo", 10, 540, 280)
    old = png.stat().st_mtime - (basemap.FRESH_DAYS + 1) * 86400
    os.utime(png, (old, old))
    os.utime(made, (old - 10, old - 10))
    basemap.webp("topo", 10, 540, 280)                  # the PNG fetched anew, the WebP made anew from it
    assert len(kartverket.asked) == 2 and made.stat().st_mtime >= png.stat().st_mtime
