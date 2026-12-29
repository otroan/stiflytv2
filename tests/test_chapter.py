"""The trial chapter of a guidebook: which text a route has, which way it is told, and the pages."""
from fastapi.testclient import TestClient
from test_tracks import AUTHOR, act, conn  # noqa: F401  (the tracks' fixture)

from stiflyt2.api.app import create_app
from stiflyt2.config import settings
from stiflyt2.domain import routes
from stiflyt2.ops import chapter


def route(**said):
    return {"name": None, "description": None, "description_back": None, "old": None, "samples": [(0, 100), (500, 300), (1000, 200)],
            "minutes": 60, "minutes_back": 50, "up_m": 200, "down_m": 100, **said}


def test_a_route_is_told_the_way_its_name_goes():
    r = route(name="Fondsbu - Skogadalsbøen", description="fra Skogadalsbøen", description_back="fra Fondsbu")
    chapter._as_named(r, ["Skogadalsbøen", "Fondsbu"])
    assert (r["description"], r["minutes"], r["up_m"], r["samples"]) == ("fra Fondsbu", 50, 100, [(0, 200), (500, 300), (1000, 100)])
    same = route(name="Fra Skogadalsbøen til Fondsbu", description="x")
    chapter._as_named(same, ["Skogadalsbøen", "Fondsbu"])
    assert same["description"] == "x" and same["minutes"] == 60


def test_a_route_has_its_own_text_else_the_old_books_else_none():
    assert chapter._text(route(description="Over brua (https://ut.no/kart/sted/1/bru#13.7/61.5/8.7) og ned.")) == ("own", "Over brua og ned.")
    assert chapter._text(route(old={"text": "Vardet.", "page": 197})) == ("old", "Vardet.")
    assert chapter._text(route(description="  ")) == ("none", "")


def test_the_chapter_is_a_page_and_a_fair_copy_has_nothing_unread(conn, monkeypatch):  # noqa: F811
    c = conn
    made = act(c, lambda: routes.make(c, c.execute("SELECT id FROM source_index.route WHERE label = 'bre18'").fetchone()[0], AUTHOR))
    act(c, lambda: routes.from_the_book(c, str(made), AUTHOR, {"book": "til-fots-i-norge-2005", "series": "Til fots i Norge", "edition": 2005, "page": 212,
                                                              "no": "18", "title": "Sprongdalshytta-Arentzbu", "time": "5 t.", "text": "Gammel tekst om ruta."}))
    monkeypatch.setattr(settings, "editor", AUTHOR)
    with TestClient(create_app()) as client:
        draft = client.get("/api/v1/chapter/bre?lang=nb")
        assert draft.status_code == 200 and "Gammel tekst om ruta." in draft.text and "En innledning må skrives" in draft.text
        assert "<b>18</b>" in draft.text and draft.text.count('class="half"') == 2
        fair = client.get("/api/v1/chapter/bre?lang=nb&as=1").text
        assert "Gammel tekst" not in fair and "En innledning" not in fair and "<b>18</b>" in fair
        assert client.get("/api/v1/chapter/zzz").status_code == 404
