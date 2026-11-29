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
on the person's machine: the assistant is given the address and a token.

```sh
.venv/bin/stiflyt2 access token kari@… "Claude Code" --through mcp     # shown once
```

The token acts as that person: what the assistant changes is recorded under
their name as having come through an assistant, a reader's assistant can only
look, and taking the person off the list shuts the token out. Run locally
(no sign-in), the endpoint needs no token and acts as the editor of the
settings. How a person connects their client is in
[An MCP server](../architecture/mcp.md).

The tools call the same domain functions as the map (`src/stiflyt2/api/mcp.py`):

- **Looking**: `find`, `route` (with its stretches and their ids), `area`,
  `areas`, `checks`, `proposed`, `turrutebasen`, `what_is_here`, `mapped_way`,
  `shared_line`, `plan_way`, `corrections_for`, `changes`.
- **Changing**: `make_yours`, `move_end`, `send_via`, `lay_out`,
  `lay_out_again`, `take_stretch_out`, `set_stretch`, `divide_stretch`,
  `describe_route`, `lay_on_mapped`, `set_state`, `approve_proposal`,
  `make_place`.
- **Taking back and telling**: `undo_last` (the assistant's own latest
  change), `redo_last` (what it took back last), `put_back` (a route, to
  before one of its changes), `report_gap`.

A tool that changes takes `dry_run`, true unless said otherwise: it says what
it would do and keeps nothing. `set_state` (done, discontinued, not published,
withdrawn) is refused unless the assistant says the person has said so. What a
tool refuses, and what fails, is kept with the feedback, through `mcp`; and
the server's instructions tell the assistant to call `report_gap` when it
cannot do what was asked.
