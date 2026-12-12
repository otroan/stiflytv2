"""Sign-in for an assistant: the service as its own authorization server, for its MCP endpoints.

An assistant's client (Claude in the browser, on the desktop or in a terminal)
can be handed a token made on the command line, which its person pastes in.
This is the other way in, and the one the clients are built for: the client is
given the address only, sends its person to the service to sign in as they do
for the pages, the person says that it may work as them, and the client is
handed a token that it renews by itself. It is OAuth 2.1 as the Model Context
Protocol asks for it (ADR-007), kept as small as that allows:

- **Who a client is** it says by the address of its own description of itself
  (a Client ID Metadata Document): its name, and where it may send a person
  back to. Only an address at a host the settings name is read
  (`oauth_client_hosts`), so nobody registers anything here, and a person is
  never sent back to somewhere nobody chose.
- **What a client gets** is a token that acts as the person, with what that
  person may do and no more, good at the one endpoint it was asked for (`/mcp`,
  or `/practice/mcp`) and nowhere else in the service. It holds for an hour; a
  second token gets the next, and is itself replaced each time.
- **What is kept** is a connection per time a person said yes
  (`access.oauth_grant`): listed with the people, and withdrawn by the person
  or by the route responsible. Taking a person off the list ends theirs.

Being let do this is a feature (`assistant`), as every part is (ADR-005).
"""
from __future__ import annotations

import base64
import hashlib
import logging
import secrets
from collections.abc import Callable, Mapping
from urllib.parse import urlsplit

import httpx
from psycopg.rows import dict_row

from stiflyt2 import access, features
from stiflyt2.config import settings

log = logging.getLogger("stiflyt2.oauth")

features.feature("assistant", "connect an assistant by signing in, to work as oneself",
                 "ask to be given the feature `assistant`")

ACCESS, REFRESH, CODE = "stf2a_", "stf2r_", "stf2c_"        # what each kind of secret begins with
SCOPE = "stiflyt"                   # the one thing there is to ask for: to work as the person
RESOURCES = ("/mcp", "/practice/mcp")       # the endpoints a token can be for
CODE_S = 300                        # how long a person's yes waits to be exchanged
AGAIN_S = 60                        # how long a renewing token may be shown again, for a client whose answer was lost
CLIENT_FRESH_S = 3600               # how long a client's description of itself is taken as read
DOC_BYTES = 32_000

# Where a client finds out how to sign in, and where it does: reached without being signed in.
PRM = "/.well-known/oauth-protected-resource"
ASM = "/.well-known/oauth-authorization-server"
AUTHORIZE, TOKEN, CONNECTIONS = "/oauth/authorize", "/oauth/token", "/oauth/connections"
OPEN = (PRM, *(PRM + r for r in RESOURCES), ASM, TOKEN)


class Problem(Exception):
    """A request that is not let through, as the protocol names it (`invalid_grant`, …) and in words."""

    def __init__(self, error: str, description: str, status: int = 400) -> None:
        super().__init__(description)
        self.error, self.description, self.status = error, description, status


def on() -> bool:
    """Whether there is sign-in for an assistant here: where people sign in at all, at a public address."""
    return bool(settings.google_client_id and settings.public_url)


def issuer() -> str:
    """The service's own address, as it names itself: what a client compares with, letter for letter."""
    return settings.public_url.rstrip("/")


def _rows(conn, sql: str, params: Mapping | tuple) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(sql, params).fetchall()


def _digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def _port(parts) -> int | None:
    return parts.port or {"https": 443, "http": 80}.get((parts.scheme or "").lower())


def resource_path(resource: str | None) -> str | None:
    """Which endpoint of ours a client means by the address it names, or None if it is none of them. A client that
    names none (one from before the protocol asked for it) means the routes themselves."""
    if not resource:
        return RESOURCES[0]
    try:
        asked, mine = urlsplit(resource.strip()), urlsplit(issuer())
        same = (asked.scheme.lower(), (asked.hostname or "").lower(), _port(asked)) == (
            mine.scheme.lower(), (mine.hostname or "").lower(), _port(mine))
    except ValueError:
        return None
    path = asked.path.rstrip("/")
    return path if same and not asked.query and not asked.fragment and path in RESOURCES else None


def resource_metadata(path: str) -> dict:
    """What an endpoint says of itself to a client that is not let in: who signs people in for it (RFC 9728)."""
    return {"resource": issuer() + path, "authorization_servers": [issuer()], "bearer_methods_supported": ["header"],
            "scopes_supported": [SCOPE],
            "resource_name": "Stiflyt v2, the practice copy" if path == RESOURCES[1] else "Stiflyt v2"}


def server_metadata() -> dict:
    """How signing in is done here (RFC 8414), as the Model Context Protocol asks for it."""
    return {"issuer": issuer(), "authorization_endpoint": issuer() + AUTHORIZE, "token_endpoint": issuer() + TOKEN,
            "response_types_supported": ["code"], "grant_types_supported": ["authorization_code", "refresh_token"],
            "code_challenge_methods_supported": ["S256"], "token_endpoint_auth_methods_supported": ["none"],
            "scopes_supported": [SCOPE, "offline_access"], "client_id_metadata_document_supported": True,
            "authorization_response_iss_parameter_supported": True}


def challenge_header(path: str) -> str:
    """What a client that is not let in at an MCP endpoint is told, to find its way to signing in."""
    return f'Bearer resource_metadata="{issuer()}{PRM}{path}", scope="{SCOPE}"'


# --- who a client is --------------------------------------------------------------------------------------------------

def _hosts() -> set[str]:
    return {h.strip().lower() for h in settings.oauth_client_hosts.split(",") if h.strip()}


def _loopback(uri: str) -> bool:
    """An address on the person's own machine, where a program listens for the answer (RFC 8252)."""
    try:
        parts = urlsplit(uri)
    except ValueError:
        return False
    return parts.scheme == "http" and parts.hostname in ("localhost", "127.0.0.1", "::1")


def _fetch(url: str) -> dict:
    """A client's description of itself, read from its address. Only ever asked of a host the settings name."""
    try:
        with httpx.Client(timeout=5, follow_redirects=False, headers={"Accept": "application/json"}) as client:
            got = client.get(url)
        if got.status_code != 200 or len(got.content) > DOC_BYTES:
            raise ValueError(f"answered {got.status_code}, {len(got.content)} bytes")
        said = got.json()
    except (httpx.HTTPError, ValueError) as e:
        raise Problem("invalid_client", f"the client's description of itself could not be read at {url}") from e
    if not isinstance(said, dict):
        raise Problem("invalid_client", f"what is at {url} is not a client's description of itself")
    return said


def _described(url: str, said: dict) -> tuple[str, list[str]]:
    """The name and the return addresses a client's description gives, if it is one we can let in."""
    if said.get("client_id") != url:
        raise Problem("invalid_client", "the client's description of itself is of another client")
    # A client that keeps no secret of its own, or that can do without one where none is asked for (ChatGPT says
    # private_key_jwt first, and none among what it can do): here it does without.
    able = said.get("token_endpoint_auth_methods_supported")
    if said.get("token_endpoint_auth_method") not in (None, "none") and not (isinstance(able, list) and "none" in able):
        raise Problem("invalid_client", "only clients that keep no secret of their own are let in here")
    uris = [u for u in said.get("redirect_uris") or [] if isinstance(u, str) and "#" not in u
            and (u.startswith("https://") or _loopback(u))][:10]
    if not uris:
        raise Problem("invalid_client", "the client's description names nowhere to send a person back to")
    name = " ".join(str(said.get("client_name") or "").split())[:80] or (urlsplit(url).hostname or url)
    return name, uris


def client(conn, client_id: str | None, *, fetch: Callable[[str], dict] | None = None) -> dict:
    """The client that asks, by the address it gives as its name: as it described itself within the hour, or read
    anew. One whose address is not at a host the settings name is not read, and not let in."""
    url = (client_id or "").strip()
    try:
        parts = urlsplit(url)
        known = (parts.scheme == "https" and (parts.hostname or "").lower() in _hosts() and parts.path not in ("", "/")
                 and parts.port in (None, 443) and not parts.fragment and not parts.username and len(url) <= 300)
    except ValueError:
        known = False
    if not known:
        raise Problem("invalid_client", "that client is not one this service lets in: the route responsible names "
                                        "the hosts whose clients are (oauth_client_hosts)")
    kept = _rows(conn, """SELECT id, name, redirect_uris, fetched_at > now() - make_interval(secs => %s) AS fresh
                          FROM access.oauth_client WHERE id = %s""", (CLIENT_FRESH_S, url))
    if kept and kept[0]["fresh"]:
        return kept[0]
    try:
        name, uris = _described(url, (fetch or _fetch)(url))
    except Problem:
        if kept:                    # it cannot be read just now: as it was when it last could
            return kept[0]
        raise
    conn.execute("""INSERT INTO access.oauth_client (id, name, redirect_uris) VALUES (%s, %s, %s)
                    ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name, redirect_uris = EXCLUDED.redirect_uris,
                                                   fetched_at = now()""", (url, name, uris))
    return {"id": url, "name": name, "redirect_uris": uris, "fresh": True}


def returns_to(known: dict, uri: str | None) -> bool:
    """Whether a client may send a person back to this address: one of those it names, letter for letter. For a
    program on the person's own machine the port is the program's to choose at the time."""
    if not uri:
        return False
    for named in known["redirect_uris"]:
        if uri == named:
            return True
        if _loopback(named) and _loopback(uri):
            a, b = urlsplit(uri), urlsplit(named)
            if (a.hostname, a.path, a.query, a.fragment) == (b.hostname, b.path, b.query, ""):
                return True
    return False


def host_of(uri: str) -> str:
    """Where an address leads, as a person is told it: the host, or that it is their own machine."""
    return "a program on this computer" if _loopback(uri) else (urlsplit(uri).hostname or uri)


# --- a person says yes ------------------------------------------------------------------------------------------------

def asked(conn, said: Mapping[str, str], *, fetch: Callable[[str], dict] | None = None) -> dict:
    """What a client asks a person for, checked. A client that is not known, or that would send the person back to
    somewhere it has not named, raises: the person is told, and sent nowhere. Anything else that is wrong with
    what is asked is the client's to be told (`wrong`: the error and its words), at the address it gave."""
    known = client(conn, said.get("client_id"), fetch=fetch)
    back = said.get("redirect_uri") or (known["redirect_uris"][0] if len(known["redirect_uris"]) == 1 else None)
    if not returns_to(known, back):
        raise Problem("invalid_request", "the client asks to send you back to an address it has not named as its own")
    wrong, path = None, resource_path(said.get("resource"))
    if said.get("response_type") != "code":
        wrong = ("unsupported_response_type", "only response_type=code is given here")
    elif said.get("code_challenge_method") != "S256" or not 43 <= len(said.get("code_challenge") or "") <= 128:
        wrong = ("invalid_request", "a code challenge of the method S256 is needed (PKCE)")
    elif path is None:
        wrong = ("invalid_target", "the resource asked for is not an endpoint of this service")
    return {"client": known, "redirect_uri": back, "state": said.get("state"), "resource": path,
            "challenge": said.get("code_challenge"), "wrong": wrong}


def allow(conn, who: access.Person, ask: dict) -> str:
    """The person has said yes: a code for the client to exchange, good once and for a few minutes."""
    code = CODE + secrets.token_urlsafe(32)
    conn.execute("""INSERT INTO access.oauth_code (digest, email, client_id, redirect_uri, challenge, resource, expires_at)
                    VALUES (%s, %s, %s, %s, %s, %s, now() + make_interval(secs => %s))""",
                 (_digest(code), who.email, ask["client"]["id"], ask["redirect_uri"], ask["challenge"], ask["resource"], CODE_S))
    return code


# --- the client gets its tokens ---------------------------------------------------------------------------------------

def _may(conn, email: str) -> access.Person | None:
    """The person, if they are listed still and may connect an assistant."""
    who = access.person(conn, email)
    return who if who and who.has("assistant") else None


def _withdraw(conn, grant_id: int | None) -> None:
    if grant_id is not None:
        conn.execute("UPDATE access.oauth_grant SET revoked_at = now() WHERE id = %s AND revoked_at IS NULL", (grant_id,))
        conn.commit()               # it stays withdrawn, whatever the request that showed the need comes to


def _issue(conn, grant_id: int) -> dict:
    token, renew = ACCESS + secrets.token_urlsafe(32), REFRESH + secrets.token_urlsafe(32)
    conn.execute("""INSERT INTO access.oauth_token (digest, grant_id, kind, expires_at) VALUES
                        (%s, %s, 'access', now() + make_interval(secs => %s)),
                        (%s, %s, 'refresh', now() + make_interval(days => %s))""",
                 (_digest(token), grant_id, settings.oauth_access_seconds, _digest(renew), grant_id, settings.oauth_refresh_days))
    # What has run out a day ago is of no use to anybody: taken away as new ones are made.
    conn.execute("DELETE FROM access.oauth_token WHERE expires_at < now() - interval '1 day'")
    conn.execute("DELETE FROM access.oauth_code WHERE expires_at < now() - interval '1 day'")
    return {"access_token": token, "token_type": "Bearer", "expires_in": settings.oauth_access_seconds,
            "refresh_token": renew, "scope": SCOPE}


def _verifies(verifier: str | None, challenge: str) -> bool:
    if not verifier or not 43 <= len(verifier) <= 128:
        return False
    made = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return secrets.compare_digest(made, challenge)


def _from_code(conn, said: Mapping[str, str]) -> dict:
    found = _rows(conn, """SELECT digest, email, client_id, redirect_uri, challenge, resource, used_at, grant_id,
                                  expires_at > now() AS good
                           FROM access.oauth_code WHERE digest = %s FOR UPDATE""", (_digest(said.get("code") or ""),))
    if not found:
        raise Problem("invalid_grant", "that code is not one given here")
    code = found[0]
    if code["used_at"]:             # shown twice: somebody else may have it, so what it became is withdrawn
        _withdraw(conn, code["grant_id"])
        raise Problem("invalid_grant", "that code has been used")
    if not code["good"]:
        raise Problem("invalid_grant", "that code has run out: ask again")
    if said.get("client_id") != code["client_id"]:
        raise Problem("invalid_grant", "that code was given to another client")
    if said.get("redirect_uri") not in (None, "", code["redirect_uri"]):
        raise Problem("invalid_grant", "the return address is not the one the code was given for")
    if said.get("resource") and resource_path(said["resource"]) != code["resource"]:
        raise Problem("invalid_target", "the code was given for another endpoint")
    if not _verifies(said.get("code_verifier"), code["challenge"]):
        raise Problem("invalid_grant", "the code verifier does not fit the challenge the code was asked with")
    if not _may(conn, code["email"]):
        raise Problem("invalid_grant", "that person may no longer connect an assistant here")
    name = conn.execute("SELECT name FROM access.oauth_client WHERE id = %s", (code["client_id"],)).fetchone()[0]
    grant_id = conn.execute("""INSERT INTO access.oauth_grant (email, client_id, client_name, resource)
                               VALUES (%s, %s, %s, %s) RETURNING id""",
                            (code["email"], code["client_id"], name, code["resource"])).fetchone()[0]
    conn.execute("UPDATE access.oauth_code SET used_at = now(), grant_id = %s WHERE digest = %s", (grant_id, code["digest"]))
    conn.execute("UPDATE access.oauth_client SET last_used_at = now() WHERE id = %s", (code["client_id"],))
    log.info("%s let %s work as them at %s (connection %s)", code["email"], name, code["resource"], grant_id)
    return _issue(conn, grant_id)


def _from_refresh(conn, said: Mapping[str, str]) -> dict:
    found = _rows(conn, """
        SELECT t.digest, t.grant_id, t.expires_at > now() AS good, t.used_at,
               t.used_at < now() - make_interval(secs => %s) AS spent, g.email, g.client_id, g.revoked_at
        FROM access.oauth_token t JOIN access.oauth_grant g ON g.id = t.grant_id
        WHERE t.digest = %s AND t.kind = 'refresh' FOR UPDATE OF t""", (AGAIN_S, _digest(said.get("refresh_token") or "")))
    if not found:
        raise Problem("invalid_grant", "that is not a token to renew with")
    token = found[0]
    if token["revoked_at"] or not token["good"]:
        raise Problem("invalid_grant", "the connection has been withdrawn or has run out: sign in again")
    if said.get("client_id") != token["client_id"]:
        raise Problem("invalid_grant", "that token was given to another client")
    if token["spent"]:              # an old one shown again, long after: it may have got into other hands
        _withdraw(conn, token["grant_id"])
        raise Problem("invalid_grant", "that token has been replaced: the connection is withdrawn, sign in again")
    if not _may(conn, token["email"]):
        raise Problem("invalid_grant", "that person may no longer connect an assistant here")
    if not token["used_at"]:
        conn.execute("UPDATE access.oauth_token SET used_at = now() WHERE digest = %s", (token["digest"],))
    return _issue(conn, token["grant_id"])


def tokens(conn, said: Mapping[str, str]) -> dict:
    """What the token endpoint answers: tokens for a code, or the next tokens for the one that renews."""
    kind = said.get("grant_type")
    if kind == "authorization_code":
        return _from_code(conn, said)
    if kind == "refresh_token":
        return _from_refresh(conn, said)
    raise Problem("unsupported_grant_type", "a code or a token to renew with is exchanged here, nothing else")


# --- a token is used --------------------------------------------------------------------------------------------------

def by_token(conn, token: str, path: str) -> access.Person | None:
    """The person a connection's token acts as, at the endpoint it was given for. None anywhere else, for a token
    that has run out, a connection withdrawn, or a person who may no longer connect an assistant."""
    if not token.startswith(ACCESS) or path not in RESOURCES:
        return None
    found = _rows(conn, """
        SELECT p.email, p.name, p.role FROM access.oauth_token t
        JOIN access.oauth_grant g ON g.id = t.grant_id JOIN access.person p ON p.email = g.email
        WHERE t.digest = %s AND t.kind = 'access' AND t.expires_at > now() AND g.revoked_at IS NULL AND g.resource = %s""",
                  (_digest(token), path))
    if not found:
        return None
    who = access.resolved(conn, access.Person(found[0]["name"], found[0]["role"], found[0]["email"], "mcp"))
    return who if who.has("assistant") else None


def seen(conn, token: str) -> None:
    """Note that a connection was used now."""
    conn.execute("""UPDATE access.oauth_grant SET last_used_at = now()
                    WHERE id = (SELECT grant_id FROM access.oauth_token WHERE digest = %s)""", (_digest(token),))


# --- what is connected ------------------------------------------------------------------------------------------------

def connections(conn, email: str | None = None) -> list[dict]:
    """The connections that hold: of one person, or of everybody. One whose renewing has run out is over."""
    return _rows(conn, """
        SELECT g.id, g.email, p.name, g.client_name, g.client_id, g.resource, g.created_at, g.last_used_at
        FROM access.oauth_grant g JOIN access.person p ON p.email = g.email
        WHERE g.revoked_at IS NULL AND (%(e)s::text IS NULL OR g.email = %(e)s)
          AND EXISTS (SELECT 1 FROM access.oauth_token t WHERE t.grant_id = g.id AND t.kind = 'refresh' AND t.expires_at > now()
                      AND (t.used_at IS NULL OR t.used_at > now() - make_interval(secs => %(again)s)))
        ORDER BY g.created_at DESC""", {"e": email, "again": AGAIN_S})


def disconnect(conn, grant_id: int, email: str | None = None) -> None:
    """Withdraw a connection: one's own, or (with no person named) anybody's."""
    if not conn.execute("""UPDATE access.oauth_grant SET revoked_at = now()
                           WHERE id = %s AND revoked_at IS NULL AND (%s::text IS NULL OR email = %s)""",
                        (grant_id, email, email)).rowcount:
        raise access.Refused(f"no connection {grant_id} is in use")
