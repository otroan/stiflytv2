"""About Stiflyt (/om) and Help (/hjelp): what is running, who made it, and the sources with their licences."""
import json

import pytest
from fastapi.testclient import TestClient

from stiflyt2.api import about
from stiflyt2.api.app import create_app
from stiflyt2.config import settings


@pytest.fixture
def client(loaded):
    with TestClient(create_app()) as c:
        yield c


def test_about_says_what_is_running_and_what_the_map_is_made_from(client, monkeypatch, tmp_path):
    stamp = tmp_path / "build.json"
    stamp.write_text(json.dumps({"commit": "abc1234", "date": "2026-12-14T23:00:00+01:00", "subject": "A change",
                                 "uncommitted_files": 0}))
    monkeypatch.setattr(about, "BUILD", stamp)
    monkeypatch.setattr(settings, "about_made_by", "The route responsible")
    a = client.get("/api/v1/about").json()
    assert a["name"] == "Stiflyt v2" and a["version"] and a["build"]["commit"] == "abc1234"
    assert a["made_by"] == "The route responsible" and a["licence"] == "Apache-2.0"
    # The packages it runs on, those it asks for itself first; the database; what the pages load in the browser.
    names = {p["name"].lower(): p for p in a["packages"]}
    assert names["fastapi"]["direct"] and names["psycopg"]["direct"] and not names["starlette"]["direct"]
    assert a["packages"][0]["direct"]
    assert a["database"]["postgresql"] and a["database"]["postgis"].startswith("3")
    assert {"name": "maplibre-gl", "version": "4.7.1"} in a["in_the_browser"]
    # The sources, each with its licence, and when it was last fetched where it is kept here.
    sources = {s["name"]: s for s in a["sources"]}
    assert sources["Turrutebasen"]["licence"] == "CC BY 4.0" and sources["Turrutebasen"]["built_at"]
    assert sources["OpenStreetMap"]["licence"] == "ODbL 1.0"


def test_about_without_a_build_stamp_says_so(client, monkeypatch, tmp_path):
    monkeypatch.setattr(about, "BUILD", tmp_path / "none.json")
    monkeypatch.setattr(settings, "about_made_by", "")
    a = client.get("/api/v1/about").json()
    assert a["build"] is None and a["made_by"] is None


def test_the_help_page_is_there_in_both_languages(client):
    # As the guide: in the language the pages last left with the browser.
    english = client.get("/hjelp")
    norwegian = client.get("/hjelp", headers={"Cookie": "stiflyt2_lang=nb"})
    assert english.status_code == norwegian.status_code == 200
    assert '<html lang="en">' in english.text and '<html lang="nb">' in norwegian.text


def test_the_about_page_is_one_page_put_into_the_language_chosen_as_it_loads(client):
    # F10: as the front page, its words are English, and the table of Norwegian puts them into Norwegian in the browser.
    page = client.get("/om", headers={"Cookie": "stiflyt2_lang=nb"})
    assert page.status_code == 200 and "lang/nb.js" in page.text and "common.js" in page.text and "About Stiflyt" in page.text
