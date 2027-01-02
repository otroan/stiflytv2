"""The register of route numbers: each route a number of its own, given once."""
import psycopg
import pytest
from conftest import role_dsn

from stiflyt2 import refusals
from stiflyt2.domain import lookup, numbers, routes

AUTHOR = "Test Editor"


@pytest.fixture
def conn(loaded):
    """A connection as the API role. Nothing a test does here is committed."""
    with psycopg.connect(role_dsn("stiflyt2_api")) as c:
        yield c
        c.rollback()


def candidate(conn, label):
    return conn.execute("SELECT id FROM source_index.route WHERE label = %s", (label,)).fetchone()[0]


def ends(conn, route):
    return [(e["lon"], e["lat"]) for e in routes.detail(conn, route)["ends"]][:2]


def test_the_next_free_number_is_one_above_the_highest_anybody_used(conn):
    used = [numbers.parse(c) for (c,) in conn.execute(
        "SELECT code FROM source_index.route UNION SELECT code FROM core.route WHERE status IN ('active', 'retired')")]
    highest = max(p[1] for p in used if p and p[0] == "bre")
    assert numbers.next_free(conn, "bre") == f"bre{highest + 1}"
    assert numbers.next_free(conn, "BRE") == numbers.next_free(conn, "bre")
    kept = numbers.keep_back(conn, "bre", AUTHOR, "a route over the glacier to come")
    assert kept["code"] == f"bre{highest + 1}" and numbers.next_free(conn, "bre") == f"bre{highest + 2}"


def test_a_number_is_of_the_registers_form_and_turrutebasens_own_stands(conn):
    made = routes.make(conn, candidate(conn, "bre18"), AUTHOR)
    with pytest.raises(refusals.Invalid, match="three letters and a number"), conn.transaction():
        routes.lay_out(conn, AUTHOR, ends(conn, made), "bre-97")
    with pytest.raises(refusals.Invalid, match="three letters and a number"), conn.transaction():
        routes.update(conn, made, routes.detail(conn, made)["version"], AUTHOR, code="breheimen18")
    # A piece's own code is the tool's, and no number: it is not looked at.
    assert numbers.why_taken(conn, "bre18/2") is None and numbers.parse("bre18/2") is None
    assert numbers.parse("jot77av") == ("jot", 77, "a", True) and numbers.parse("har40a") == ("har", 40, "a", False)


def test_a_number_turrutebasen_has_for_another_line_is_not_given(conn):
    made = routes.make(conn, candidate(conn, "bre18"), AUTHOR)
    with pytest.raises(refusals.Conflict, match="Turrutebasen has bre22 for another line"), conn.transaction():
        routes.lay_out(conn, AUTHOR, ends(conn, made), "bre22")
    with pytest.raises(refusals.Conflict, match="Turrutebasen has bre22 for another line"), conn.transaction():
        routes.update(conn, made, routes.detail(conn, made)["version"], AUTHOR, code="bre22")
    # Its own number, and one nobody has, it may have.
    free = numbers.next_free(conn, "bre")
    routes.update(conn, made, routes.detail(conn, made)["version"], AUTHOR, code=free)
    routes.update(conn, made, routes.detail(conn, made)["version"], AUTHOR, code="bre18")
    assert routes.detail(conn, made)["code"] == "bre18"
    # Found where it is so already (from before the register): the area's checks say so.
    conn.execute("UPDATE core.route SET code = 'bre22' WHERE id = %s", (made,))
    told = [c for c in lookup.checks(conn, "bre")["checks"] if c["kind"] == "number"]
    assert told and "bre22" in told[0]["text"] and told[0]["routes"][0]["id"] == made


def test_a_number_another_route_of_ours_holds_is_told_and_the_checks_go_on(conn):
    # As after an override (ryf77 given to the book's route, Turrutebasen's ryf77 our ryf77/2): the checks say so,
    # and the area's other checks are still made.
    made = routes.make(conn, candidate(conn, "bre18"), AUTHOR)
    routes.update(conn, made, routes.detail(conn, made)["version"], AUTHOR, code="bre18/2")
    other = routes.make(conn, candidate(conn, "bre22"), AUTHOR)
    conn.execute("UPDATE core.route SET code = 'bre18' WHERE id = %s", (other,))
    found = lookup.checks(conn, "bre")["checks"]
    told = [c for c in found if c["kind"] == "number" and "held by bre18/2" in c["text"]]
    assert told and told[0]["routes"][0]["id"] == other


def test_a_number_is_not_given_out_again(conn):
    made = routes.make(conn, candidate(conn, "bre18"), AUTHOR)
    free = numbers.next_free(conn, "bre")
    old = routes.lay_out(conn, AUTHOR, ends(conn, made), free, "Den gamle vegen")
    assert numbers.register(conn, "bre")["numbers"][-1]["routes"][0]["id"] == old
    routes.retire(conn, old, AUTHOR)
    with pytest.raises(refusals.Conflict, match="withdrawn: a number is not given out again"), conn.transaction():
        routes.lay_out(conn, AUTHOR, ends(conn, made), free)
    assert numbers.next_free(conn, "bre") != free
    # An earlier code of a route is taken too.
    routes.update(conn, made, routes.detail(conn, made)["version"], AUTHOR, code=numbers.next_free(conn, "bre"))
    with pytest.raises(refusals.Conflict, match="was the number of"), conn.transaction():
        routes.lay_out(conn, AUTHOR, ends(conn, made), "bre18")
    # A route made again from the Turrutebasen route it was made from has its number back.
    again = routes.make(conn, candidate(conn, "bre19"), AUTHOR)
    routes.retire(conn, again, AUTHOR)
    assert routes.detail(conn, routes.make(conn, candidate(conn, "bre19"), AUTHOR))["code"] == "bre19"


def test_a_number_kept_back_is_used_up_by_the_route_that_takes_it_or_let_go(conn):
    made = routes.make(conn, candidate(conn, "bre18"), AUTHOR)
    kept = numbers.keep_back(conn, "bre", AUTHOR, "the way over Smørstabbreen")
    with pytest.raises(refusals.Conflict, match="kept back for a route to come: the way over"), conn.transaction():
        numbers.keep_back(conn, "bre", AUTHOR, "another", kept["code"])
    with pytest.raises(refusals.Invalid, match="is no number of"), conn.transaction():
        numbers.keep_back(conn, "bre", AUTHOR, "elsewhere", "jot999")
    with pytest.raises(refusals.Conflict, match="Turrutebasen has bre22"), conn.transaction():
        numbers.keep_back(conn, "bre", AUTHOR, "taken", "bre22")
    listed = {n["code"]: n for n in numbers.register(conn, "bre")["numbers"]}
    assert listed[kept["code"]]["state"] == "kept back" and listed["bre22"]["state"] == "turrutebasen"
    route = routes.lay_out(conn, AUTHOR, ends(conn, made), kept["code"])
    assert conn.execute("SELECT route_id::text FROM core.route_number WHERE code = %s",
                        (kept["code"],)).fetchone() == (route,)
    assert {n["code"]: n for n in numbers.register(conn, "bre")["numbers"]}[kept["code"]]["state"] == "in use"
    other = numbers.keep_back(conn, "bre", AUTHOR, "a maybe")
    numbers.let_go(conn, other["code"], AUTHOR)
    with pytest.raises(refusals.NotFound), conn.transaction():
        numbers.let_go(conn, other["code"], AUTHOR)
    assert numbers.keep_back(conn, "bre", AUTHOR, "after all", other["code"])["code"] == other["code"]


def test_a_withdrawn_piece_of_turrutebasens_does_not_hold_its_number(conn):
    # fem6/1, a stray bit of fem6 by Ellefsplass, withdrawn: its number is asked off it, and fem6 is the route's.
    made = routes.make(conn, candidate(conn, "bre18"), AUTHOR)
    conn.execute("UPDATE core.route SET code = 'bre49' WHERE id = %s", (made,))
    assert numbers._turrutebasen(conn, "bre49", made)
    piece = routes.make(conn, candidate(conn, "bre49"), AUTHOR, code=numbers.next_free(conn, "bre"))
    routes.retire(conn, piece, AUTHOR, "a stray bit")
    assert not numbers._turrutebasen(conn, "bre49", made)


def test_a_number_held_by_a_piece_that_is_a_route_of_yours_says_so_and_what_to_do(conn):
    """ble3 in three pieces, made as ble3/1, ble3/2 and ble3/3: ble3/3 could not be given ble3 while the others held
    it, and the refusal said only that Turrutebasen had ble3 for another line."""
    piece = routes.make(conn, candidate(conn, "bre62"), AUTHOR)
    conn.execute("UPDATE core.route SET code = 'bre62/2', code_provisional = true WHERE id = %s", (piece,))
    other = routes.make(conn, candidate(conn, "bre18"), AUTHOR)
    said = numbers.why_taken(conn, "bre62", route_id=other)
    assert said == ("bre62 is held by bre62/2, a route of yours made from Turrutebasen's bre62: withdraw bre62/2 "
                    "saying why, or take it into this route as a piece, first")
    # Withdrawn, the piece holds it no more.
    routes.retire(conn, piece, AUTHOR, "a stray piece")
    assert numbers.why_taken(conn, "bre62", route_id=other) is None


def test_a_number_goes_to_a_piece_of_it_when_the_route_that_had_it_gives_it_up(conn):
    # hed1, 445 km over many routes, and the book's hed1 beside it as hed1/bok: the long one steps aside.
    long = routes.make(conn, candidate(conn, "bre18"), AUTHOR)
    piece = routes.lay_out(conn, AUTHOR, ends(conn, long), "bre18/bok")
    other = routes.make(conn, candidate(conn, "bre22"), AUTHOR)
    assert "already used" in numbers.why_taken(conn, "bre18", route_id=piece)
    routes.update(conn, long, routes.detail(conn, long)["version"], AUTHOR, code="bre18/lang")
    assert "was the number of bre18/lang before" in numbers.why_taken(conn, "bre18", route_id=other)
    routes.update(conn, piece, routes.detail(conn, piece)["version"], AUTHOR, code="bre18")
    assert routes.detail(conn, piece)["code"] == "bre18"
    # It has it for good: the checks do not say that another had it.
    assert numbers.why_taken(conn, "bre18", route_id=piece) is None
    assert "already used" in numbers.why_taken(conn, "bre18", route_id=long)


def test_a_route_of_ours_under_a_code_that_is_no_number_is_listed_last(conn):
    # Of routes withdrawn long ago, some have a code with a nought (jot03): the register is read all the same.
    made = routes.make(conn, candidate(conn, "bre18"), AUTHOR)
    conn.execute("UPDATE core.route SET code = 'bre03', status = 'retired' WHERE id = %s", (made,))
    listed = numbers.register(conn, "bre")["numbers"]
    assert listed[-1]["code"] == "bre03" and listed[-1]["state"] == "withdrawn"


def test_every_number_is_in_one_list_with_what_has_it(conn):
    from io import BytesIO

    from openpyxl import load_workbook

    from stiflyt2 import say
    from stiflyt2.domain import numberlist

    a = routes.make(conn, candidate(conn, "bre18"), AUTHOR)
    b = routes.make(conn, candidate(conn, "bre22"), AUTHOR)
    routes.update(conn, a, routes.detail(conn, a)["version"], AUTHOR, name="=Trial", maintainers=["DNT | DNT Oslo og Omegn"], utno_id=1234)
    routes.update(conn, b, routes.detail(conn, b)["version"], AUTHOR, code=numbers.next_free(conn, "bre"))
    now = routes.detail(conn, b)["code"]
    kept = numbers.keep_back(conn, "bre", AUTHOR, "til en rute som kommer")["code"]
    rows = numberlist.listed(conn)
    by = {r["code"]: r for r in rows}
    assert len(by) == len(rows)
    first = by["bre18"]
    assert (first["state"], first["name"], first["who"], first["utno"], first["open"], first["area_name"]) == ("in use", "=Trial", ["DNT Oslo og Omegn"], 1234, "bre18", "Breheimen")
    assert first["metres"] == routes.detail(conn, a)["length"]["on_foot_m"]
    assert (by["bre22"]["state"], by["bre22"]["note"], by["bre22"]["open"]) == ("before", f"now {now}", now)
    assert by[kept]["state"] == "kept back" and "til en rute som kommer" in by[kept]["note"]
    assert by["bre8v"]["season"] == "winter" and by["bre8v"]["state"] == "turrutebasen"
    order = [r["code"] for r in rows if r["area"] == "bre" and r["season"] == "summer" and numbers.parse(r["code"]) and not numbers.parse(r["code"])[2]]
    assert order == sorted(order, key=lambda c: numbers.parse(c)[1])           # by the number: bre9 before bre18
    routes.retire(conn, a, AUTHOR)
    # Withdrawn, made again and withdrawn again: one number, once.
    routes.retire(conn, routes.make(conn, candidate(conn, "bre18"), AUTHOR), AUTHOR)
    assert [r["state"] for r in numberlist.listed(conn) if r["code"] == "bre18"] == ["withdrawn"]
    # Chosen among, by everything at once; every word is to be there.
    def ask(**k):
        return [r["code"] for r in numberlist.chosen(rows, **k)]

    assert ask(words="trial OSLO") == ["bre18"] and ask(words="trial bergen") == [] and ask(state="kept back", area="BRE") == [kept]
    assert "bre18" in ask(who="DNT Oslo og Omegn", state="in use") and "bre8v" in ask(season="winter") and "bre18" in ask(done=False)
    # A route with an end at no place can be asked for; a number that is no route of ours in use is not one.
    assert first["unnamed"] is (not (first["from"] and first["to"])) and by["bre22"]["unnamed"] is False
    assert set(ask(unnamed=True)) == {r["code"] for r in rows if r["unnamed"]} and not set(ask(unnamed=True)) & set(ask(unnamed=False))
    assert "bre18" in ask(unnamed=first["unnamed"], state="in use")
    with say.speaking("nb"):
        sheet = load_workbook(BytesIO(numberlist.workbook([first, by["bre22"]]))).active
    table = list(sheet.iter_rows(values_only=True))
    assert table[0][:5] == ("Nummer", "Navn", "Fra", "Til", "Km") and table[1][0] == "bre18" and table[1][1] == "'=Trial"      # no formula
    assert table[1][8:10] == ("I bruk", "Nei") and table[1][12].endswith("/1234") and table[2][9] is None and sheet.auto_filter.ref == "A1:M3"
    assert table[1][10] == "Ingen har gått gjennom den" and table[2][10] is None


def test_the_list_says_whose_line_is_yet_to_be_confirmed_and_puts_the_most_pressing_first(conn):
    from stiflyt2.domain import numberlist

    seen, noted, _, twice = (routes.make(conn, candidate(conn, c), AUTHOR) for c in ("bre18", "bre17", "bre14", "bre22"))
    version = lambda i: routes.detail(conn, i)["version"]
    routes.review(conn, seen, version(seen), AUTHOR)
    routes.to_manual(conn, noted, version(noted), AUTHOR, "Which side of the lake?")
    # One that goes a stretch twice: a second way beside one of its own, between the same points.
    edge = conn.execute("INSERT INTO core.edge DEFAULT VALUES RETURNING id").fetchone()[0]
    revision = conn.execute("""INSERT INTO core.edge_revision (edge_id, rev_no, kind, geom, a_node, b_node, origin, changeset_id, author)
                               SELECT %s, 1, v.kind, v.geom, v.a_node, v.b_node, v.origin, v.changeset_id, v.author
                               FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id JOIN core.edge_revision v ON v.id = e.current_revision_id
                               WHERE l.route_id = %s AND v.a_node <> v.b_node LIMIT 1 RETURNING id""", (edge, twice)).fetchone()[0]
    conn.execute("UPDATE core.edge SET current_revision_id = %s WHERE id = %s", (revision, edge))
    conn.execute("INSERT INTO core.route_leg (route_id, seq, edge_id) SELECT %s, max(seq) + 1, %s FROM core.route_leg WHERE route_id = %s", (twice, edge, twice))
    rows = numberlist.listed(conn)
    by = {r["code"]: r for r in rows}
    assert [by[c]["look"] for c in ("bre18", "bre17", "bre14", "bre22")] == [None, "noted", "new", "broken"]
    assert by["bre17"]["doubt"] == "Which side of the lake?" and "twice" in by["bre22"]["doubt"] and by["bre14"]["doubt"] is None
    found = [r["code"] for r in numberlist.chosen(rows, look="any", order="look")]
    assert found.index("bre22") < found.index("bre17") < found.index("bre14") and "bre18" not in found
    assert [r["code"] for r in numberlist.chosen(rows, look="noted")] == ["bre17"]


def test_routes_are_in_the_order_of_their_numbers_the_same_way_everywhere(conn):
    right = ["jot3", "jot03", "jot9", "jot10", "jot10v", "jot10v/2", "ron12v/1", "ron34", "ron35", "ron35a", "ron35b", "ron36", "ron36v", "ron100"]
    assert sorted(set(right), key=numbers.order) == right
    assert [c for (c,) in conn.execute("SELECT c FROM unnest(%s::text[]) c ORDER BY core.by_number(c)", (right[::-1],))] == right
