"""A practice copy says that it is one: in what the pages are told, to an assistant, and it warns of no nightly job."""
from fastapi.testclient import TestClient
from test_mcp import rpc

from stiflyt2.api.app import create_app
from stiflyt2.config import settings


def test_a_practice_copy_says_so_to_the_pages_and_to_an_assistant(loaded, monkeypatch):
    monkeypatch.setattr(settings, "editor", "Test Editor")
    with TestClient(create_app()) as client:
        # The real one says nothing of practice.
        assert client.get("/api/v1/auth/me").json()["practice"] is None
        told = rpc(client, "initialize")["result"]
        assert told["instructions"].startswith("Stiflyt v2 holds") and "practice" not in told["serverInfo"]["title"]
        assert "warnings" in client.get("/api/v1/health").json()

        monkeypatch.setattr(settings, "practice", "2026-11-30")
        assert client.get("/api/v1/auth/me").json()["practice"] == "2026-11-30"
        told = rpc(client, "initialize")["result"]
        assert told["instructions"].startswith("THIS IS A PRACTICE COPY, made from the real routes on 2026-11-30")
        assert "Stiflyt v2 holds" in told["instructions"] and told["serverInfo"]["title"].endswith("(practice copy)")
        # It has no nightly jobs of its own, and so nothing to warn of.
        assert client.get("/api/v1/health").json() == {"checked_at": None, "copied_at": None, "copies": 0, "warnings": []}


def test_the_pages_mark_a_practice_copy(loaded):
    with TestClient(create_app()) as client:
        shared = client.get("/static/common.js").text
        assert "function practiceMark(me)" in shared and "Practice copy." in shared
        for page in ("/", "/ruter"):
            assert "/static/common.css" in client.get(page).text
        assert "practiceMark(me)" in client.get("/static/front/start.js").text and "practiceMark(me)" in client.get("/ruter").text
        assert "body.practice header .top" in client.get("/static/common.css").text
