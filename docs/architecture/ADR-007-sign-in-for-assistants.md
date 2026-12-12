# ADR-007: Sign-in for an assistant

Status: built 2026-12-01 (`src/stiflyt2/oauth.py`, `api/oauth.py`; import
migration `0031`). Tried the same day with Claude Code end to end against a
trial instance. Trying it from Claude's chat apps is left, and listed at the
end.

## The problem

An assistant reaches the routes through the MCP endpoint, as a person. Until
now the only way in was a token made on the command line by the route
responsible and handed over, which the person pastes into their client. That
works in Claude Code. In Claude's chat apps (the desktop app, claude.ai, the
phone) a connector can carry such a token only through a field that is in beta
for a limited set of organisations, and on a Team or Enterprise plan a connector
has one credential for everybody. So most people could not connect at all, and
those who could were holding a long-lived secret that works on the whole API.

What the clients are built for is signing in: the client is given the address,
sends its person to the service, the person says yes, and the client is handed
a token it renews by itself. The Model Context Protocol says how (OAuth 2.1,
with its own rules on top).

## Decision

1. **The service is its own authorization server**, at its own address. It
   signs people in with what it has (Google, the list of people), and adds only
   what the protocol asks for: a description of each MCP endpoint that says who
   signs people in for it (RFC 9728), a description of how (RFC 8414), a page
   that asks the person, and an endpoint that exchanges the person's yes for
   tokens. No other service is brought in, and nothing is added to what the
   proxy or Google are told.

2. **A client says who it is by the address of its own description of itself**
   (a Client ID Metadata Document), and only an address at a host the settings
   name is read (`oauth_client_hosts`, `claude.ai` unless said otherwise).
   Nobody registers a client here: the protocol's other way, where any program
   registers itself, is not offered. So there is nothing for a stranger to
   write, the service fetches nothing from an address a stranger chose, and a
   person is never sent back to anywhere but where a named client has said:
   Claude's own address, or a program listening on the person's own machine.
   Claude's clients prefer this way when it is offered. Another client is let in
   by naming its host in the settings.

3. **A token is for one endpoint**: `/mcp`, or `/practice/mcp`, by the address
   the client named when it asked. It is refused anywhere else in the service.
   A token made by hand is good on the whole API as before; this kind is not.
   Who owns the ground, which the assistant has no tool for, stays out of its
   reach in fact and not only by what tools there are.

4. **It acts as the person, with what the person may do, and is recorded as
   having come through an assistant**, exactly as a token made by hand. There
   are no scopes to choose between: what a person may do is said in the list
   of people, in one place.

5. **The token that works holds for an hour; the one that renews it is replaced
   each time it is used.** One shown again long after it was replaced may be in
   other hands: the whole connection is then withdrawn. A code (what the
   person's yes gives) is good once, for five minutes, for the client that
   asked and with the proof it asked with (PKCE, S256); shown twice, what it
   became is withdrawn. Only digests are kept, and none of it is in the nightly
   copies: after a copy is put back, each assistant sends its person to sign in
   again.

6. **What is kept is a connection**: this person let this client in at this
   endpoint, since when, last used when. It is listed with the people on the
   command line and on a page of the person's own, and withdrawn from either.
   Taking a person off the list ends theirs.

7. **Connecting an assistant this way is a feature** (`assistant`, ADR-005):
   for nobody, for those it is given to, or for everybody who is let in. It
   holds for what is connected too: taken from a person, their assistants stop
   at once.

8. **The check against pages of other sites stays where it guards something.**
   The MCP endpoint refused any request that named another origin, so that a
   page elsewhere could not ask as the one signed in in the browser. An
   assistant's own servers name their own origin, and carry a token of their
   own: a request with a token is let through whatever origin it names. One
   without is refused as before.

## What it costs

The service can now give out credentials, which until now only the database's
owner could (the people and the tokens made by hand are still theirs alone to
change). It does so only on the page where a signed-in person says yes, to a
client of a named host. That page says who asks, as whom, what it will be able
to do, and where the person is sent; it cannot be shown inside another page;
and its answer is taken only from the form this browser was shown.

## What is left

- Trying it from Claude's chat apps (a custom connector with the address, then
  "Connect"), which needs a person with an account to do it. Claude's own
  description of itself and its return address were read from the server and
  are let in; the round trip itself is tried with Claude Code only.
- Other clients than Claude's. Each is a host to name; one that can only
  register itself (the way not offered here) would need that built. ChatGPT
  describes itself as Claude does (at `chatgpt.com/oauth/client.json`), with
  `private_key_jwt` first and `none` among what it can do: a client that can
  do without a secret is let in since 2026-12-12, and `chatgpt.com` is named
  on the server at the route responsible's asking.
- A token can be handed back by the client when it is removed there (RFC
  7009). Not built: Claude Code does not do it, and a connection is withdrawn
  here.
