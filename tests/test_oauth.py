"""Sign-in for an assistant: a client is given the address only, its person says yes, and it works as them."""
import base64
import hashlib
import re
from urllib.parse import parse_qs, urlsplit

import psycopg
import pytest
from conftest import TEST_DB
from fastapi.responses import RedirectResponse
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from stiflyt2 import access, oauth
from stiflyt2.api import auth
from stiflyt2.api.app import create_app
from stiflyt2.cli import app as cli
from stiflyt2.config import settings

V1 = "/api/v1"
HOME = "https://testserver"
KARI, PER = "kari@example.org", "per@example.org"
BROWSER = {"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}
CLAUDE = "https://claude.ai/oauth/mcp-oauth-client-metadata"
CLAUDE_BACK = "https://claude.ai/api/mcp/auth_callback"
TERMINAL = "https://claude.ai/oauth/claude-code-client-metadata"
SAID = {CLAUDE: {"client_id": CLAUDE, "client_name": "Claude", "redirect_uris": [CLAUDE_BACK],
                 "grant_types": ["authorization_code", "refresh_token"], "token_endpoint_auth_method": "none"},
        TERMINAL: {"client_id": TERMINAL, "client_name": "Claude Code", "token_endpoint_auth_method": "none",
                   "redirect_uris": ["http://localhost/callback", "http://127.0.0.1/callback"]}}
VERIFIER = "a-verifier-of-the-length-the-protocol-asks-for-0123456789"
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b"=").decode()
HELLO = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "claude-ai", "version": "1"}}}


class Google:
    """Stands in for Google: sends the browser away and back, and says who signed in."""

    def __init__(self, **said):
        self.said = said

    async def authorize_redirect(self, request, redirect_uri):
        return RedirectResponse(f"https://accounts.example/o/oauth2?redirect_uri={redirect_uri}")

    async def authorize_access_token(self, request):
        return {"userinfo": self.said}


@pytest.fixture
def owner(loaded):
    with psycopg.connect(dbname=TEST_DB, autocommit=True) as conn:
        conn.execute("SET ROLE stiflyt2_owner")
        yield conn
        conn.execute("DELETE FROM access.person WHERE email LIKE '%@example.org'")
        conn.execute("DELETE FROM access.oauth_client")
        conn.execute("DELETE FROM access.feature WHERE key = 'assistant'")


@pytest.fixture
def signed(owner, monkeypatch):
    """The service as it runs behind the proxy: people sign in. Claude's clients describe themselves as they do."""
    monkeypatch.setattr(settings, "google_client_id", "client-id")
    monkeypatch.setattr(settings, "google_client_secret", "client-secret")
    monkeypatch.setattr(settings, "session_secret", "a secret for the tests only")
    monkeypatch.setattr(settings, "public_url", HOME)
    monkeypatch.setattr(auth, "REMEMBER_S", 0)
    monkeypatch.setenv("STIFLYT2_MIGRATE_URL", f"postgresql+psycopg:///{TEST_DB}")      # where the command line goes
    read = []

    def described(url):
        read.append(url)
        if url not in SAID:
            raise oauth.Problem("invalid_client", "nothing is there")
        return SAID[url]

    monkeypatch.setattr(oauth, "_fetch", described)
    with TestClient(create_app(), base_url=HOME, follow_redirects=False) as client:
        client.read = read
        yield client


def sign_in(client, monkeypatch, email):
    monkeypatch.setattr(auth, "google", lambda: Google(email=email, email_verified=True))
    client.get(f"{V1}/auth/login")
    assert client.get(f"{V1}/auth/callback").status_code == 302


def asking(**other):
    return {"response_type": "code", "client_id": CLAUDE, "redirect_uri": CLAUDE_BACK, "state": "st-1", "scope": "stiflyt",
            "resource": f"{HOME}/mcp", "code_challenge": CHALLENGE, "code_challenge_method": "S256", **other}


def answer(client, ask, say="allow"):
    """The page that asks, and the person's answer to it: where they are sent, and with what."""
    page = client.get(oauth.AUTHORIZE, params=ask, headers=BROWSER)
    assert page.status_code == 200, page.text
    key = re.search(r"name=key value='([^']+)'", page.text).group(1)
    sent = client.post(oauth.AUTHORIZE, data={**ask, "key": key, "answer": say})
    assert sent.status_code == 303, sent.text
    to = urlsplit(sent.headers["location"])
    return page, f"{to.scheme}://{to.netloc}{to.path}", {k: v[0] for k, v in parse_qs(to.query).items()}


def exchange(program, code, **other):
    return program.post(oauth.TOKEN, data={"grant_type": "authorization_code", "code": code, "code_verifier": VERIFIER,
                                           "client_id": CLAUDE, "redirect_uri": CLAUDE_BACK, "resource": f"{HOME}/mcp", **other})


def connect(signed, monkeypatch, owner, email=KARI, name="Kari Nordmann", role="reader"):
    """A person listed, given the feature and signed in, who lets Claude in: the program's client and its tokens."""
    access.add(owner, email, name, role, "test")
    access.grant(owner, email, "assistant", True, "test")
    sign_in(signed, monkeypatch, email)
    _, _, back = answer(signed, asking())
    program = TestClient(signed.app, base_url=HOME, follow_redirects=False)
    got = exchange(program, back["code"])
    assert got.status_code == 200, got.text
    return program, got.json()


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_a_client_that_is_not_let_in_is_told_where_its_person_signs_in(signed):
    program = TestClient(signed.app, base_url=HOME, follow_redirects=False)
    no = program.post("/mcp", json=HELLO)
    assert (no.status_code, no.headers["www-authenticate"]) == (
        401, f'Bearer resource_metadata="{HOME}/.well-known/oauth-protected-resource/mcp", scope="stiflyt"')
    # The endpoint says who signs people in for it: at its own path first, and at the root the same.
    for path in ("/.well-known/oauth-protected-resource/mcp", "/.well-known/oauth-protected-resource"):
        assert program.get(path).json() == {
            "resource": f"{HOME}/mcp", "authorization_servers": [HOME], "bearer_methods_supported": ["header"],
            "scopes_supported": ["stiflyt"], "resource_name": "Stiflyt v2"}
    practising = program.get("/.well-known/oauth-protected-resource/practice/mcp").json()
    assert practising["resource"] == f"{HOME}/practice/mcp" and practising["authorization_servers"] == [HOME]
    assert 'resource_metadata="https://testserver/.well-known/oauth-protected-resource/practice/mcp"' in (
        program.post("/practice/mcp", json=HELLO).headers["www-authenticate"])
    # And how signing in is done: by the client's own description of itself, with PKCE, and nobody registers here.
    how = program.get("/.well-known/oauth-authorization-server").json()
    assert how["issuer"] == HOME and how["authorization_endpoint"] == f"{HOME}/oauth/authorize"
    assert how["token_endpoint"] == f"{HOME}/oauth/token" and "registration_endpoint" not in how
    assert how["code_challenge_methods_supported"] == ["S256"] and how["token_endpoint_auth_methods_supported"] == ["none"]
    assert how["client_id_metadata_document_supported"] is True and how["authorization_response_iss_parameter_supported"] is True
    assert how["grant_types_supported"] == ["authorization_code", "refresh_token"]
    # The rest of the service still says no more than that one is not signed in.
    assert program.get(f"{V1}/areas").headers["www-authenticate"] == 'Bearer realm="stiflyt2"'


def test_run_locally_there_is_no_sign_in_for_an_assistant(loaded, monkeypatch):
    monkeypatch.setattr(settings, "editor", "Test Editor")
    with TestClient(create_app()) as client:
        for path in ("/.well-known/oauth-protected-resource/mcp", "/.well-known/oauth-authorization-server"):
            assert client.get(path).status_code == 404
        assert client.post(oauth.TOKEN, data={"grant_type": "refresh_token"}).status_code == 404
        assert client.post("/mcp", json=HELLO).status_code == 200       # as before: it acts as the editor of the settings


def test_a_person_lets_claude_in_and_it_works_as_them_at_that_endpoint_only(signed, owner, monkeypatch):
    access.add(owner, KARI, "Kari Nordmann", "reader", "test")
    access.grant(owner, KARI, "assistant", True, "test")
    # Sent here by the client before being signed in: to the sign-in, and back with all that was asked.
    away = signed.get(oauth.AUTHORIZE, params=asking(), headers=BROWSER)
    assert away.status_code == 302 and away.headers["location"].startswith(f"{V1}/auth/login?next=/oauth/authorize%3F")
    monkeypatch.setattr(auth, "google", lambda: Google(email=KARI, email_verified=True))
    signed.get(away.headers["location"])
    again = signed.get(f"{V1}/auth/callback").headers["location"]
    assert again.startswith("/oauth/authorize?") and parse_qs(urlsplit(again).query)["code_challenge"] == [CHALLENGE]

    page, to, back = answer(signed, asking())
    # The page says who asks, as whom, what it may do, and where the answer goes.
    for told in ("<strong>Claude</strong> (of claude.ai)", "as <strong>Kari Nordmann</strong>", "It cannot change anything",
                 "sent back to <strong>claude.ai</strong>"):
        assert told in page.text, told
    assert page.headers["x-frame-options"] == "DENY" and page.headers["cache-control"] == "no-store"
    assert to == CLAUDE_BACK and back["state"] == "st-1" and back["iss"] == HOME and back["code"].startswith("stf2c_")
    assert signed.read == [CLAUDE]          # read once, from the address the client gave as its name

    program = TestClient(signed.app, base_url=HOME, follow_redirects=False)
    got = exchange(program, back["code"])
    said = got.json()
    assert got.status_code == 200 and got.headers["cache-control"] == "no-store"
    assert (said["token_type"], said["expires_in"], said["scope"]) == ("Bearer", 3600, "stiflyt")
    assert said["access_token"].startswith("stf2a_") and said["refresh_token"].startswith("stf2r_")

    # It is let in at the endpoint, as her: it looks, and a change is refused in the words a reader gets.
    assert program.post("/mcp", json=HELLO, headers=bearer(said["access_token"])).json()["result"]["serverInfo"]["name"] == "stiflyt2"
    # An assistant's own servers name their own origin: with a token that is theirs to carry, not refused.
    assert program.post("/mcp", json=HELLO, headers={**bearer(said["access_token"]), "Origin": "https://claude.ai"}).status_code == 200
    change = program.post("/mcp", headers=bearer(said["access_token"]), json={
        "jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "sign_site", "arguments": {
            "area": "bre", "site": "node:00000000-0000-0000-0000-000000000000", "name": "x", "dry_run": True}}}).json()
    assert change["result"]["isError"] and "signed in to look" in change["result"]["content"][0]["text"]
    # Nowhere else: not the rest of the service, not the other endpoint. And only the one that works, not the one that renews.
    assert program.get(f"{V1}/areas", headers=bearer(said["access_token"])).status_code == 401
    assert program.post("/practice/mcp", json=HELLO, headers=bearer(said["access_token"])).status_code == 401
    assert program.post("/mcp", json=HELLO, headers=bearer(said["refresh_token"])).status_code == 401

    # It is listed with her, on the command line and in her own page.
    ran = CliRunner().invoke(cli, ["access", "list"])
    listed = ran.output
    assert "connection" in listed, (listed, ran.exception)
    number = int(re.search(r"connection (\d+): Claude, since", listed).group(1))
    mine = signed.get(oauth.CONNECTIONS, headers=BROWSER)
    assert "<strong>Claude</strong>, connected" in mine.text and f"action='/oauth/connections/{number}'" in mine.text
    assert "assistant" in signed.get(f"{V1}/auth/me").json()["features"]


def test_the_token_that_renews_is_replaced_each_time_and_an_old_one_shown_again_ends_the_connection(signed, owner, monkeypatch):
    program, first = connect(signed, monkeypatch, owner)

    def renew(token, **other):
        return program.post(oauth.TOKEN, data={"grant_type": "refresh_token", "refresh_token": token, "client_id": CLAUDE, **other})

    second = renew(first["refresh_token"])
    assert second.status_code == 200 and second.json()["refresh_token"] != first["refresh_token"]
    assert program.post("/mcp", json=HELLO, headers=bearer(second.json()["access_token"])).status_code == 200
    # Shown again at once (the answer may have been lost on the way): the next ones are given again.
    assert renew(first["refresh_token"]).status_code == 200
    # Another client cannot renew with it, and a made-up one is no token.
    for wrong in (renew(second.json()["refresh_token"], client_id=TERMINAL), renew("stf2r_nothing")):
        assert (wrong.status_code, wrong.json()["error"]) == (400, "invalid_grant")
    # Shown again long after it was replaced: it may be in other hands, so the whole connection is withdrawn.
    owner.execute("UPDATE access.oauth_token SET used_at = now() - interval '10 minutes' WHERE used_at IS NOT NULL")
    late = renew(first["refresh_token"])
    assert (late.status_code, late.json()["error"]) == (400, "invalid_grant") and "withdrawn" in late.json()["error_description"]
    assert program.post("/mcp", json=HELLO, headers=bearer(second.json()["access_token"])).status_code == 401
    assert renew(second.json()["refresh_token"]).json()["error"] == "invalid_grant"
    assert "connection" not in CliRunner().invoke(cli, ["access", "list"]).output


def test_a_code_is_good_once_for_the_client_that_asked_with_the_proof_it_asked_with(signed, owner, monkeypatch):
    access.add(owner, KARI, "Kari Nordmann", "reader", "test")
    access.grant(owner, KARI, "assistant", True, "test")
    sign_in(signed, monkeypatch, KARI)
    program = TestClient(signed.app, base_url=HOME, follow_redirects=False)
    _, _, back = answer(signed, asking())
    for wrong in ({"code_verifier": "another-verifier-of-the-length-the-protocol-asks-for-01"}, {"client_id": TERMINAL},
                  {"redirect_uri": "https://claude.ai/elsewhere"}, {"resource": f"{HOME}/practice/mcp"}):
        no = exchange(program, back["code"], **wrong)
        assert no.status_code == 400 and no.json()["error"] in ("invalid_grant", "invalid_target"), wrong
    assert exchange(program, "stf2c_made-up").json()["error"] == "invalid_grant"
    assert program.post(oauth.TOKEN, data={"grant_type": "password"}).json()["error"] == "unsupported_grant_type"
    got = exchange(program, back["code"]).json()        # none of that used it up: the right client still gets its tokens
    assert program.post("/mcp", json=HELLO, headers=bearer(got["access_token"])).status_code == 200
    # Shown a second time, somebody else has it too: refused, and what it became is withdrawn.
    assert exchange(program, back["code"]).json()["error"] == "invalid_grant"
    assert program.post("/mcp", json=HELLO, headers=bearer(got["access_token"])).status_code == 401
    # One that has run out is no good either.
    _, _, late = answer(signed, asking())
    owner.execute("UPDATE access.oauth_code SET expires_at = now() - interval '1 second' WHERE used_at IS NULL")
    assert "run out" in exchange(program, late["code"]).json()["error_description"]


def test_only_a_client_of_a_host_that_is_named_is_let_ask_and_only_back_to_where_it_has_said(signed, owner, monkeypatch):
    access.add(owner, KARI, "Kari Nordmann", "reader", "test")
    access.grant(owner, KARI, "assistant", True, "test")
    sign_in(signed, monkeypatch, KARI)
    # A client from anywhere else is not read, and the person is sent nowhere.
    for client_id in ("https://evil.example/client.json", "http://claude.ai/oauth/mcp-oauth-client-metadata", "https://claude.ai/",
                      "https://claude.ai.evil.example/x", "made-up", ""):
        no = signed.get(oauth.AUTHORIZE, params=asking(client_id=client_id), headers=BROWSER)
        assert no.status_code == 400 and "not one this service lets in" in no.text and "location" not in no.headers, client_id
    assert signed.read == []
    # Nor one of a named host whose description is of another client, or is not there.
    monkeypatch.setitem(SAID, "https://claude.ai/oauth/other", {**SAID[CLAUDE]})
    for client_id in ("https://claude.ai/oauth/other", "https://claude.ai/oauth/nothing"):
        assert signed.get(oauth.AUTHORIZE, params=asking(client_id=client_id), headers=BROWSER).status_code == 400
    # A known client that would send her back to somewhere it has not named: she is told, and sent nowhere.
    for back in ("https://evil.example/api/mcp/auth_callback", "https://claude.ai/api/mcp/auth_callback/x", "https://claude.ai/"):
        no = signed.get(oauth.AUTHORIZE, params=asking(redirect_uri=back), headers=BROWSER)
        assert no.status_code == 400 and "has not named as its own" in no.text and "location" not in no.headers, back
    # What else is wrong with what it asks is the client's to be told, at its own address.
    for wrong, error in (({"code_challenge_method": "plain"}, "invalid_request"), ({"code_challenge": ""}, "invalid_request"),
                         ({"response_type": "token"}, "unsupported_response_type"), ({"resource": "https://other.example/mcp"}, "invalid_target"),
                         ({"resource": f"{HOME}/api/v1/areas"}, "invalid_target")):
        sent = signed.get(oauth.AUTHORIZE, params=asking(**wrong), headers=BROWSER)
        said = parse_qs(urlsplit(sent.headers["location"]).query)
        assert sent.status_code == 302 and sent.headers["location"].startswith(CLAUDE_BACK + "?"), wrong
        assert (said["error"], said["state"], said["iss"]) == ([error], ["st-1"], [HOME]), wrong
    # She says no: the client is told so, and gets nothing.
    _, to, back = answer(signed, asking(), say="deny")
    assert to == CLAUDE_BACK and back["error"] == "access_denied" and "code" not in back
    # An answer that did not come from the page she was shown is not taken: without its key, or from another site.
    assert signed.post(oauth.AUTHORIZE, data={**asking(), "key": "guessed", "answer": "allow"}).status_code == 400
    page = signed.get(oauth.AUTHORIZE, params=asking(), headers=BROWSER)
    key = re.search(r"name=key value='([^']+)'", page.text).group(1)
    assert signed.post(oauth.AUTHORIZE, data={**asking(), "key": key, "answer": "deny"},
                       headers={"Origin": "https://evil.example"}).status_code == 400
    # A browser that says its answer comes from "null" (Chrome, from a page that sends no referrer) is answered: the
    # key decides. And the page sends a referrer to itself only, so that a browser says where an answer comes from.
    assert page.headers["referrer-policy"] == "same-origin"
    sent = signed.post(oauth.AUTHORIZE, data={**asking(), "key": key, "answer": "deny"}, headers={"Origin": "null"})
    assert sent.status_code == 303 and "access_denied" in sent.headers["location"]
    assert not owner.execute("SELECT count(*) FROM access.oauth_grant").fetchone()[0]


def test_a_program_on_the_persons_own_machine_listens_at_a_port_of_its_choosing(signed, owner, monkeypatch):
    access.add(owner, KARI, "Kari Nordmann", "editor", "test")
    access.grant(owner, KARI, "assistant", True, "test")
    sign_in(signed, monkeypatch, KARI)
    here = asking(client_id=TERMINAL, redirect_uri="http://localhost:53124/callback")
    page, to, back = answer(signed, here)
    assert "<strong>Claude Code</strong>" in page.text and "a program on this computer" in page.text
    assert "change the routes, the places and the signs, as you may" in page.text
    assert to == "http://localhost:53124/callback" and back["code"]
    program = TestClient(signed.app, base_url=HOME, follow_redirects=False)
    got = exchange(program, back["code"], client_id=TERMINAL, redirect_uri="http://localhost:53124/callback")
    assert got.status_code == 200
    for elsewhere in ("http://localhost:53124/other", "http://evil.example:53124/callback", "https://localhost/callback"):
        assert signed.get(oauth.AUTHORIZE, params={**here, "redirect_uri": elsewhere}, headers=BROWSER).status_code == 400, elsewhere


def test_who_may_connect_an_assistant_is_said_like_any_other_feature_and_holds_for_what_is_connected(signed, owner, monkeypatch):
    program, got = connect(signed, monkeypatch, owner)
    token = bearer(got["access_token"])
    assert program.post("/mcp", json=HELLO, headers=token).status_code == 200
    # The feature taken from her: what is connected stops, and cannot renew.
    access.grant(owner, KARI, "assistant", False, "test")
    assert program.post("/mcp", json=HELLO, headers=token).status_code == 401
    renewed = program.post(oauth.TOKEN, data={"grant_type": "refresh_token", "refresh_token": got["refresh_token"], "client_id": CLAUDE})
    assert renewed.json()["error"] == "invalid_grant"
    no = signed.get(oauth.AUTHORIZE, params=asking(), headers=BROWSER)
    assert no.status_code == 403 and "not switched on for you" in no.text
    # The feature as a whole: for nobody, or for everybody who is let in.
    access.grant(owner, KARI, "assistant", True, "test")
    access.set_state(owner, "assistant", "off", "test")
    assert program.post("/mcp", json=HELLO, headers=token).status_code == 401
    access.grant(owner, KARI, "assistant", None, "test")
    access.set_state(owner, "assistant", "all", "test")
    assert program.post("/mcp", json=HELLO, headers=token).status_code == 200
    # The practice copy is another endpoint, for those who have it to practise in.
    no = signed.get(oauth.AUTHORIZE, params=asking(resource=f"{HOME}/practice/mcp"), headers=BROWSER)
    assert no.status_code == 403 and "no practice copy" in no.text
    # A program with a token is not a person saying yes.
    made = access.new_token(owner, KARI, "mcp", "by hand")
    assert program.get(oauth.AUTHORIZE, params=asking(), headers={**BROWSER, **bearer(made)}).status_code == 401
    assert program.get(oauth.CONNECTIONS, headers={**BROWSER, **bearer(made)}).status_code == 401
    # Taken off the list, everything of hers ends.
    access.remove(owner, KARI)
    assert program.post("/mcp", json=HELLO, headers=token).status_code == 401


def test_a_connection_is_withdrawn_by_its_person_or_from_the_command_line(signed, owner, monkeypatch):
    program, got = connect(signed, monkeypatch, owner)
    access.add(owner, PER, "Per Hansen", "reader", "test")
    access.grant(owner, PER, "assistant", True, "test")
    mine = signed.get(oauth.CONNECTIONS, headers=BROWSER)
    number, key = re.search(r"action='/oauth/connections/(\d+)'", mine.text).group(1), re.search(r"name=key value='([^']+)'", mine.text).group(1)
    # Not by a form from somewhere else, and not by somebody else: one with a form of his own that this browser was shown.
    assert signed.post(f"{oauth.CONNECTIONS}/{number}", data={"key": "guessed"}).status_code == 400
    other = TestClient(signed.app, base_url=HOME, follow_redirects=False)
    sign_in(other, monkeypatch, PER)
    theirs = re.search(r"name=key value='([^']+)'", other.get(oauth.AUTHORIZE, params=asking(), headers=BROWSER).text).group(1)
    assert "No assistant is connected as you" in other.get(oauth.CONNECTIONS, headers=BROWSER).text
    assert other.post(f"{oauth.CONNECTIONS}/{number}", data={"key": theirs}).status_code == 303
    assert program.post("/mcp", json=HELLO, headers=bearer(got["access_token"])).status_code == 200
    # By herself.
    gone = signed.post(f"{oauth.CONNECTIONS}/{number}", data={"key": key})
    assert (gone.status_code, gone.headers["location"]) == (303, oauth.CONNECTIONS)
    assert program.post("/mcp", json=HELLO, headers=bearer(got["access_token"])).status_code == 401
    assert "No assistant is connected as you" in signed.get(oauth.CONNECTIONS, headers=BROWSER).text
    # And by the route responsible, on the command line.
    _, _, back = answer(signed, asking())
    again = exchange(program, back["code"]).json()
    number = re.search(r"connection (\d+): Claude", CliRunner().invoke(cli, ["access", "list"]).output).group(1)
    assert CliRunner().invoke(cli, ["access", "disconnect", number]).output.strip() == f"connection {number} is withdrawn"
    assert program.post("/mcp", json=HELLO, headers=bearer(again["access_token"])).status_code == 401
    assert CliRunner().invoke(cli, ["access", "disconnect", number]).exit_code == 1


def test_a_client_that_can_do_without_a_secret_is_let_in_where_its_host_is_named(signed, owner, monkeypatch):
    """ChatGPT describes itself with private_key_jwt first, and none among what it can do."""
    chatgpt, back = "https://chatgpt.com/oauth/client.json", "https://chatgpt.com/connector_platform_oauth_redirect"
    said = {"client_id": chatgpt, "client_name": "ChatGPT", "redirect_uris": [back], "token_endpoint_auth_method": "private_key_jwt",
            "token_endpoint_auth_methods_supported": ["none", "private_key_jwt"], "grant_types": ["authorization_code", "refresh_token"]}
    monkeypatch.setitem(SAID, chatgpt, said)
    access.add(owner, KARI, "Kari Nordmann", "reader", "test")
    access.grant(owner, KARI, "assistant", True, "test")
    sign_in(signed, monkeypatch, KARI)
    ask = asking(client_id=chatgpt, redirect_uri=back)
    # Its host not named: not let in, and not read.
    no = signed.get(oauth.AUTHORIZE, params=ask, headers=BROWSER)
    assert no.status_code == 400 and "oauth_client_hosts" in no.text and chatgpt not in signed.read
    # Named: let in, and it gets its tokens without a secret, with the proof it asked with.
    monkeypatch.setattr(settings, "oauth_client_hosts", "claude.ai, chatgpt.com")
    page, to, got = answer(signed, ask)
    assert "ChatGPT" in page.text and to == back and got["state"] == "st-1"
    program = TestClient(signed.app, base_url=HOME, follow_redirects=False)
    tokens = exchange(program, got["code"], client_id=chatgpt, redirect_uri=back)
    assert tokens.status_code == 200, tokens.text
    assert program.post("/mcp", json=HELLO, headers=bearer(tokens.json()["access_token"])).status_code == 200
    # One that can only sign in with a key of its own is not let in.
    with pytest.raises(oauth.Problem, match="keep no secret"):
        oauth._described(chatgpt, {**said, "token_endpoint_auth_methods_supported": ["private_key_jwt"]})
