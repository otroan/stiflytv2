"""How large a request may be, and whether the service is alive: before anything else reads a request, and with no
sign-in for a check from outside."""
import pytest
from fastapi.testclient import TestClient

from stiflyt2.api import limits
from stiflyt2.api.app import create_app
from stiflyt2.config import settings

PAGE = {"X-Stiflyt-Through": "viewer"}


def test_each_way_in_has_its_limit():
    assert limits.limit_for("/api/v1/photos") == limits.UPLOAD_BYTES
    assert limits.limit_for("/practice/api/v1/tracks") == limits.UPLOAD_BYTES
    assert limits.limit_for("/api/v1/reports/3f1c/files") == limits.UPLOAD_BYTES
    assert limits.limit_for("/oauth/token") == limits.SIGN_IN_BYTES
    assert limits.limit_for("/api/v1/owned/routes/x/end") == limits.OTHER_BYTES


@pytest.fixture
def client(loaded, monkeypatch):
    monkeypatch.setattr(settings, "editor", "Test Editor")
    with TestClient(create_app()) as c:
        yield c


def test_a_request_larger_than_it_may_be_is_refused_before_it_is_read(client):
    # Saying how large it is: refused at once.
    said = client.post("/oauth/token", content=b"x" * (limits.SIGN_IN_BYTES + 1),
                       headers={"Content-Type": "application/x-www-form-urlencoded"})
    assert said.status_code == 413 and "64 kB" in said.json()["detail"]
    # Not saying (sent in pieces): cut off when it passes the limit, as the endpoint reads it.
    def pieces():
        for _ in range(limits.OTHER_BYTES // 100_000 + 2):
            yield b" " * 100_000
    said = client.post("/mcp", content=pieces(), headers={**PAGE, "Content-Type": "application/json"})
    assert said.status_code == 413
    # Within it, the request is answered as ever.
    assert client.post("/oauth/token", content=b"grant_type=nothing",
                       headers={"Content-Type": "application/x-www-form-urlencoded"}).status_code != 413
    assert client.get("/api/v1/owned/areas", headers=PAGE).status_code == 200


def test_whether_the_service_is_alive_is_said_to_anybody(client, monkeypatch):
    monkeypatch.setattr(settings, "editor", "")
    monkeypatch.setattr(settings, "google_client_id", "client-id")
    monkeypatch.setattr(settings, "session_secret", "a secret for the tests only")
    told = client.get("/api/v1/alive")
    assert told.status_code == 200 and told.json() == {"alive": True}


def test_every_answer_is_kept_out_of_other_sites_and_says_its_type(client):
    """The security review (2026-12-26): no page inside another site's, no type guessed, no address told elsewhere."""
    for at in ("/", "/api/v1/owned/areas", "/static/common.js", "/api/v1/alive", "/nothing-here"):
        got = client.get(at, headers=PAGE)
        assert (got.headers["x-frame-options"], got.headers["x-content-type-options"], got.headers["referrer-policy"]) == (
            "DENY", "nosniff", "same-origin"), at
