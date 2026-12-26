"""Practice: a copy that says that it is one, and the way to it from the real pages for those who have the feature."""
import json

import httpx
import psycopg
import pytest
from conftest import TEST_DB
from fastapi.testclient import TestClient
from test_mcp import rpc

from stiflyt2 import access
from stiflyt2.api import auth
from stiflyt2.api import practice as practice_api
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
        assert "function practiceMark(me, footer)" in shared and "Practice copy." in shared
        for page in ("/", "/ruter"):
            assert "/static/common.css" in client.get(page).text
        assert "practiceMark(me, " in client.get("/static/front/start.js").text and "practiceMark(me, " in client.get("/static/editor/start.js").text
        assert "function practise(on)" in shared and "practice/api/v1/" in shared
        assert "body.practice header .top" in client.get("/static/common.css").text


# ---- practising from the real pages: what is asked is sent on to the copy, which is told who asks ----

KARI, PER = "kari@example.org", "per@example.org"
WORD = "the word the two share"


@pytest.fixture
def owner(loaded):
    with psycopg.connect(dbname=TEST_DB, autocommit=True) as conn:
        conn.execute("SET ROLE stiflyt2_owner")
        yield conn
        conn.execute("DELETE FROM access.person WHERE email LIKE '%@example.org'")
        conn.execute("DELETE FROM access.feature WHERE key = 'practice'")


@pytest.fixture
def signed(owner, monkeypatch, tmp_path):
    """The service as it runs behind the proxy: people sign in. With no practice copy beside it yet."""
    monkeypatch.setattr(settings, "google_client_id", "client-id")
    monkeypatch.setattr(settings, "google_client_secret", "client-secret")
    monkeypatch.setattr(settings, "session_secret", "a secret for the tests only")
    monkeypatch.setattr(settings, "public_url", "https://testserver")
    monkeypatch.setattr(settings, "practice_dir", tmp_path)
    monkeypatch.setattr(auth, "REMEMBER_S", 0)
    with TestClient(create_app(), base_url="https://testserver", follow_redirects=False) as client:
        yield client


class Copy:
    """Stands in for the practice copy: keeps what it was asked, and answers as it is told to."""

    def __init__(self, monkeypatch) -> None:
        self.asked: list[httpx.Request] = []
        self.answer = lambda request: httpx.Response(200, json={"asked": request.url.path}, headers={"Cache-Control": "no-cache", "Set-Cookie": "x=1"})
        monkeypatch.setattr(practice_api, "_client", httpx.AsyncClient(transport=httpx.MockTransport(self._take), base_url="http://copy"))

    def _take(self, request: httpx.Request) -> httpx.Response:
        self.asked.append(request)
        return self.answer(request)


def test_what_a_practising_person_asks_is_sent_on_to_the_copy_with_who_they_are(signed, owner, monkeypatch, tmp_path):
    access.add(owner, KARI, "Kari Nordmann", "reader", "test")
    access.add(owner, PER, "Per Hansen", "editor", "test")
    hers = {"Authorization": f"Bearer {access.new_token(owner, KARI, 'mcp', 'her assistant')}"}
    his = {"Authorization": f"Bearer {access.new_token(owner, PER, 'api', 'a script')}"}
    copy = Copy(monkeypatch)

    # Practice is a feature: not hers until it is given her, and nobody's who is not signed in.
    assert signed.get("/practice/api/v1/areas", headers=hers).json()["detail"].startswith("that is not switched on for you")
    nobody = signed.get("/practice/mcp")
    assert nobody.status_code == 401 and "Bearer" in nobody.headers["www-authenticate"]
    access.grant(owner, KARI, "practice", True, "test")
    assert signed.get("/api/v1/auth/me", headers=hers).json()["practice_offered"] is False      # no copy on this server yet
    assert signed.get("/practice/api/v1/areas", headers=hers).status_code == 503 and copy.asked == []

    # With a copy beside it (the word they share is there to read), she is offered it; he, without the feature, is not.
    (tmp_path / "key").write_text(f"{WORD}\n")
    assert signed.get("/api/v1/auth/me", headers=hers).json()["practice_offered"] is True
    assert signed.get("/api/v1/auth/me", headers=his).json()["practice_offered"] is False
    assert signed.get("/practice/api/v1/areas", headers=his).status_code == 403

    # What she asks is the copy's /api/v1/… and /mcp, with the question and what was sent, and with who she is: the
    # real service's word for it, not her own, and none of what she signed in here with.
    got = signed.post("/practice/api/v1/owned/routes/plan?season=winter", json={"points": [[7, 61]]},
                      headers={**hers, "X-Stiflyt-Person": PER, "X-Stiflyt-Vouched": "her own word", "X-Stiflyt-As": "reader"})
    assert (got.status_code, got.json(), got.headers["cache-control"]) == (200, {"asked": "/api/v1/owned/routes/plan"}, "no-cache")
    assert "set-cookie" not in got.headers
    sent = copy.asked[-1]
    assert (sent.method, sent.url.path, sent.url.query, json.loads(sent.content)) == ("POST", "/api/v1/owned/routes/plan", b"season=winter", {"points": [[7, 61]]})
    assert (sent.headers["x-stiflyt-vouched"], sent.headers["x-stiflyt-person"], sent.headers["x-stiflyt-came"]) == (WORD, KARI, "mcp")
    assert sent.headers["x-stiflyt-as"] == "reader" and "authorization" not in sent.headers and "cookie" not in sent.headers
    assert signed.post("/practice/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}, headers=hers).json() == {"asked": "/mcp"}

    # Signing in and out are the real one's, and nothing but the API and the assistant's door is sent on.
    for path in ("api/v1/auth/logout", "api/v1/auth/login", "static/common.js", "ruter"):
        assert signed.get(f"/practice/{path}", headers=hers).status_code == 404
    assert signed.post("/practice/api/v1/feedback", json={}, headers={**hers, "Origin": "https://evil.example"}).status_code == 403
    # Known here and not in the copy (listed after it was made): told so, and not sent to sign in again.
    copy.answer = lambda request: httpx.Response(401, json={"detail": "not signed in"})
    away = signed.get("/practice/api/v1/auth/me", headers=hers)
    assert away.status_code == 403 and "made before you were listed" in away.json()["detail"]
    # The copy away: said, as a fault of the way there.

    def gone(request):
        raise httpx.ConnectError("nobody answers", request=request)
    copy.answer = gone
    assert signed.get("/practice/api/v1/areas", headers=hers).json() == {"detail": "the practice copy does not answer"}


def test_a_practice_copy_takes_the_real_services_word_for_who_asks_and_nobody_elses(signed, owner, monkeypatch):
    access.add(owner, KARI, "Kari Nordmann", "editor", "test")           # an editor in the copy, whatever she is in the real one
    vouched = {"X-Stiflyt-Vouched": WORD, "X-Stiflyt-Person": KARI, "X-Stiflyt-Came": "viewer"}
    # The real service takes nobody's word: the same headers there are just headers.
    assert signed.get("/api/v1/auth/me", headers=vouched).status_code == 401
    monkeypatch.setattr(settings, "practice", "2026-11-30")
    assert signed.get("/api/v1/auth/me", headers=vouched).status_code == 401      # a copy that was given no word takes none
    monkeypatch.setattr(settings, "practice_key", WORD)
    me = signed.get("/api/v1/auth/me", headers=vouched).json()
    assert (me["name"], me["role"], me["edits"], me["through"], me["practice"], me["practice_offered"]) == (
        "Kari Nordmann", "editor", True, "viewer", "2026-11-30", False)
    assert signed.get("/api/v1/auth/me", headers={**vouched, "X-Stiflyt-Came": "mcp"}).json()["through"] == "mcp"
    assert signed.get("/api/v1/auth/me", headers={**vouched, "X-Stiflyt-Came": "anything"}).json()["through"] == "api"
    # Another word, or somebody the copy does not have: not let in.
    assert signed.get("/api/v1/auth/me", headers={**vouched, "X-Stiflyt-Vouched": "another word"}).status_code == 401
    assert signed.get("/api/v1/auth/me", headers={**vouched, "X-Stiflyt-Person": PER}).status_code == 401
    # And a copy sends nobody on to a copy of its own.
    assert signed.get("/practice/api/v1/areas", headers=vouched).status_code in (403, 503)
