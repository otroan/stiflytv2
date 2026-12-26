# An assistant, and looking things up

Working on the routes by talking to an assistant, and the questions the API answers. Part of the reference to Stiflyt v2; the overview is the [README](../../README.md).

## Looking things up

What a person sees at a glance on the map, as questions that can be asked:
for an assistant working through the API, and for checking by hand. All of
them only read.

| Question | Asked with |
|---|---|
| Everything in Turrutebasen that carries a route number: its candidates, and each segment with its id, length, the numbers on it, what it follows, marked or not, who maintains it, the name it lies by, and the routes of yours over it | `GET /api/v1/turrutebasen/{code}`, `stiflyt2 turrutebasen jot48` |
| What lies around a point, nearest first: names, mapped paths and roads, Turrutebasen segments, stretches and junctions of yours, places | `GET /api/v1/here?lon=&lat=&radius_m=` |
| The shortest way over mapped paths and roads through some points: its length, how much is path and how much road, and how much of it a named route of yours already follows | `POST /api/v1/mapped-way` |
| What two routes of yours share, and how far each goes alone | `GET /api/v1/same-line?a=&b=` |
| The odd things of an area | `GET /api/v1/areas/{area}/checks`, `stiflyt2 checks jot`, "Odd things to look at" in the area section |

The odd things are found by counting what is otherwise only seen: two routes
that share nine tenths of the longer one (jot3 and jot4 on one line), a
route under 100 m (a number on a stray bit), a number that is another one
with a zero put in (jot03), a maintainer that is none ("Test turlag"), a
line that goes at least 60 m out and the same way back, and a stretch that
Turrutebasen has unmarked or in terrain by a glacier's name and that is not
said to be glacier. Each is a sentence with a spot on the map. None is
certainly wrong: they are where to look. Candidates you have withdrawn or
taken out of a route are left out.

## An assistant: the MCP server

`POST /mcp` on the same service speaks the Model Context Protocol, so that a
person can work on the routes by talking to an assistant. Nothing is installed
on the person's machine: the assistant is given the address, and its person
signs in to let it work as them ([ADR-007](../architecture/ADR-007-sign-in-for-assistants.md)).
The older way is a token made on the command line and handed over:

```sh
.venv/bin/stiflyt2 access token kari@… "Claude Code" --through mcp     # shown once
```

Either way the assistant acts as that person: what it changes is recorded
under their name as having come through an assistant, a reader's assistant can
only look, and taking the person off the list shuts it out. Run locally (no
sign-in), the endpoint needs neither and acts as the editor of the settings.
How a person connects their client is below, in "Connecting Claude"; why the
tools are what they are is in [An MCP server](../architecture/mcp.md).

## Connecting Claude (or ChatGPT)

A person needs one thing: the address of the service with `/mcp` at the end.
The assistant sends them to the service to sign in, as they do for the pages,
and to a page that says who is asking and what it will be able to do. "Allow"
connects it. It then works as the person, with what that person may do and no
more, at that address only.

**Claude's desktop app, claude.ai and the phone.** In Claude: Customize,
Connectors, Add, "Add custom connector"; give it a name and the address
`https://stiflyt.example.org/mcp`; then "Connect". A connector belongs to the
person's Claude account, so it is there on every device. On a Team or
Enterprise plan an owner adds the connector once and each member connects with
their own sign-in. The calls come from Anthropic's servers and not from the
person's machine, so the service has to be public over HTTPS, as it is behind
its proxy. Built to Anthropic's documentation (read 2026-12-01). The first
tries from these apps (2026-12-12) came to the page that asks and were refused
at "Allow": the page sent no referrer, so Chrome said the answer came from
"null", and that was taken for another site. Put right the same day.

**ChatGPT** (let in from 2026-12-12, `chatgpt.com` named among the hosts): in
ChatGPT's settings for connectors, a new connector with the address
`https://stiflyt.example.org/mcp` and OAuth as its authentication; it describes
itself at `https://chatgpt.com/oauth/client.json`, and signs in here with no
secret of its own (it can do either). The rest is as for Claude.

**Claude Code** (tried 2026-12-01, version 2.1.330). Once, in a terminal:

```
claude mcp add --transport http stiflyt https://stiflyt.example.org/mcp --scope user
claude mcp login stiflyt
```

The second opens the browser to sign in (inside a session, `/mcp` does the
same). `--scope user` makes the server available whatever folder one works in.
`claude mcp list` then says "Connected"; `claude mcp logout stiflyt` and
`claude mcp remove stiflyt` take it away on that machine. What is added this
way is also there in the Code tab of the desktop app and in the VS Code
extension.

**Then ask in plain words**: "what is odd in Jotunheimen?", "where does jot74
go?", "what hangs at the sign site Austra?". One who may change routes can go
on to "carry jot64 on to Fannaråkhytta, show me first": a change is tried dry
and told before it is made.

**To practise** (those who have the feature `practice`): the same, with
`/practice/mcp` at the end of the address. It is a connection of its own, and
what the assistant does through it is done in the practice copy and nowhere
else.

**What is connected as you** is listed at `/oauth/connections` ("Assistants"
in the person menu at the right end of the band), each with "Disconnect". The route responsible
sees everybody's in `stiflyt2 access list` and withdraws one with
`stiflyt2 access disconnect N`.

**Who may**: connecting an assistant by signing in is the feature `assistant`,
switched as any other (`stiflyt2 access feature assistant all`, or
`stiflyt2 access give kari@… assistant`). What an assistant changes is limited as its person is
(ADR-010): a change that reaches a route outside is refused, saying so. Which clients are let ask is said in
the settings: those whose own description of themselves is at a host named in
`STIFLYT2_OAUTH_CLIENT_HOSTS` (`claude.ai` unless said otherwise; on the server
`claude.ai,chatgpt.com`). A client is let in where it keeps no secret of its
own, or can do without one (ChatGPT names `private_key_jwt` first and `none`
among what it can do).

### With a token instead

For a program that cannot send a person to sign in, or where signing in is
not wanted, the route responsible makes a token (above) and hands it over
privately. It is as good as a password, is good on the whole API and not only
here, and holds until it is withdrawn (`stiflyt2 access revoke N`).

```
claude mcp add --transport http stiflyt https://stiflyt.example.org/mcp --header "Authorization: Bearer stf2_…" --scope user
```

A client that is given a token this way does not ask its person to sign in. In
Claude's chat apps a connector can carry a token only under "Request headers"
(the header `authorization`, the value `Bearer stf2_…` typed in full, "No sign
in" under Authentication), which is in beta for a limited set of
organisations.

## The tools

The tools call the same domain functions as the map (`api/route_tools.py`, `api/sign_tools.py`, and each
feature's in its own module; the protocol is `api/mcp.py`):

- **Looking**: `find`, `route` (with its stretches and their ids), `area`,
  `areas`, `checks`, `proposed`, `turrutebasen`, `what_is_here`, `mapped_way`,
  `shared_line`, `plan_way`, `corrections_for`, `changes`.
- **Changing**: `make_yours`, `made_from`, `move_end`, `send_via`, `lay_out`,
  `lay_out_again`, `take_stretch_out`, `set_stretch`, `divide_stretch`,
  `describe_route`, `lay_on_mapped`, `set_state`, `manual`, `approve_proposal`,
  `make_place`.

`made_from` says afterwards that a route of ours is a candidate of
Turrutebasen's: one laid out anew (`lay_out`) over the candidate's own
stretches, with its number or another, instead of being made from it. Its line
is not changed. It is linked as a route made from the candidate is: the
candidate is no longer listed as not ours, Kartverket is asked to change the
route it has (its name, its line, who maintains it) instead of to make a new
one with that number, and who maintains it and its grading are taken from
Turrutebasen where the route says nothing. Dry, it says how much of the
candidate the route runs on; it is refused where that is half or less (lay it
on the candidate's line first, or take the candidate in as a piece), where the
candidate is another route's, or of the other season. Over HTTP:
`POST /api/v1/owned/routes/{id}/made-from` `{version, candidate_id, dry_run}`.
Undo takes it back, the link with it (since domain migration `d0023` what a
route or a stretch comes from is logged for undo).
- **Taking back and telling**: `undo_last` (the assistant's own latest
  change), `redo_last` (what it took back last), `put_back` (a route, to
  before one of its changes), `report_gap`.

A tool that changes takes `dry_run`, true unless said otherwise: it says what
it would do and keeps nothing. `set_state` (done, discontinued, not published,
withdrawn) is refused unless the assistant says the person has said so. What a
tool refuses, and what fails, is kept with the feedback, through `mcp`; and
the server's instructions tell the assistant to call `report_gap` when it
cannot do what was asked.
