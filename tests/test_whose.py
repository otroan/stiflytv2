"""Who maintains a route: names that Turrutebasen spells in more than one way are one maintainer."""
import psycopg
import pytest
from conftest import role_dsn

from stiflyt2.domain import area_names, places, report, routes, whose


def test_names_are_compared_without_case_or_the_dnt_in_front():
    assert {whose.norm(n) for n in ("DNT | DNT Oslo og omegn", "DNT Oslo og Omegn", " DNT |  DNT Oslo og Omegn ",
                                    "dnt|dnt oslo og omegn")} == {"dnt oslo og omegn"}
    assert whose.kin("DNT | DNT Oslo og omegn") == ["dnt oslo og omegn"] and whose.is_home("dnt oslo og Omegn")
    assert whose.kin("DNT | DNT Lillehammer") == ["dnt lillehammer"] and whose.kin(None) is None
    assert whose.bare(["DNT", " dnt "]) and not whose.bare(["DNT", "DNT | DNT Telemark"]) and not whose.bare([])


def test_a_route_that_says_only_dnt_is_dnt_oslo_og_omegns_where_it_meets_its_routes_and_no_one_elses(loaded):
    """bre14 runs on bre18: said to be only DNT's, it is DNT Oslo og omegn's, until a route it meets is DNT Telemark's."""
    with psycopg.connect(role_dsn("stiflyt2_import")) as c:
        try:
            label = dict(c.execute("SELECT label, id FROM source_index.route WHERE area_prefix = 'bre'").fetchall())
            c.execute("UPDATE source_index.route SET maintainers = '{DNT}' WHERE label = 'bre14'")
            whose._kept.clear()
            assert label["bre14"] in whose.home_dnt(c)
            # Asked of the database with the routes' ids: bre14 counts as DNT Oslo og omegn's, a name alone does not.
            found = {lab for (lab,) in c.execute(
                "SELECT r.label FROM source_index.route r WHERE r.area_prefix = 'bre' AND " + whose.sql("r.maintainers", "r.id"),
                whose.params(c, "DNT Oslo og Omegn"))}
            assert "bre14" in found and "bre14" not in {lab for (lab,) in c.execute(
                "SELECT r.label FROM source_index.route r WHERE r.area_prefix = 'bre' AND " + whose.sql("r.maintainers"),
                whose.params(c, "DNT Oslo og Omegn"))}
            # A route it meets is another association's: then nobody can say from the routes whose it is.
            c.execute("UPDATE source_index.route SET maintainers = '{DNT | DNT Telemark}' WHERE label = 'bre18'")
            whose._kept.clear()
            assert label["bre14"] not in whose.home_dnt(c)
        finally:
            c.rollback()
            whose._kept.clear()


@pytest.fixture
def conn(loaded):
    """A connection as the API role. Nothing a test does here is committed."""
    with psycopg.connect(role_dsn("stiflyt2_api")) as c:
        yield c
        c.rollback()


def test_an_area_is_made_yours_for_one_maintainer_only(conn):
    # As the database compares them, the same as here: a name alone, "DNT" not among them.
    said = conn.execute("SELECT m FROM unnest(%(names)s::text[]) m WHERE " + whose.sql("ARRAY[m]"),
                        {"names": ["DNT Oslo og Omegn", "DNT", "DNT | DNT Lillehammer", "Lom kommune"],
                         **whose.params(conn, "DNT | DNT Oslo og omegn")}).fetchall()
    assert [m for (m,) in said] == ["DNT Oslo og Omegn"]

    clean = {label for (label,) in conn.execute(
        "SELECT r.label FROM source_index.route r JOIN source_index.route_shape s ON s.route_id = r.id "
        "WHERE r.area_prefix = 'bre' AND s.shape = 'line'")}
    before = {code for (code,) in conn.execute("SELECT code FROM core.route WHERE status = 'active'")}
    # For a maintainer that looks after none of them: nothing is made, no place and no route.
    places_before = conn.execute("SELECT count(*) FROM core.place WHERE status = 'confirmed'").fetchone()[0]
    assert places.make_default(conn, "bre", "DNT | Bergen og Hordaland Turlag")["made"] == 0
    assert routes.make_default(conn, "bre", "DNT | Bergen og Hordaland Turlag")["made"] == 0
    assert conn.execute("SELECT count(*) FROM core.place WHERE status = 'confirmed'").fetchone()[0] == places_before
    # For DNT Oslo og omegn, in any spelling: theirs are made.
    places.make_default(conn, "bre", "dnt oslo og omegn")
    done = routes.make_default(conn, "bre", "DNT Oslo og Omegn")
    made = {code for (code,) in conn.execute("SELECT code FROM core.route WHERE status = 'active'")} - before
    assert made and made <= clean and done["made"] == len(made)
    # And the numbers of the area for that maintainer count the variants and "DNT" alone as theirs.
    every = report.areas(conn)["all"]["turrutebasen"]["ground_m"]
    home = report.areas(conn, "DNT | DNT Oslo og omegn")["all"]["turrutebasen"]["ground_m"]
    assert 0 < home <= every and report.areas(conn, "dnt oslo og omegn")["all"]["turrutebasen"]["ground_m"] == home


def test_a_route_that_says_only_dnt_in_an_area_that_is_one_associations_is_that_associations(loaded, monkeypatch):
    """With Breheimen taken to be Luster Turlag's for the test, bre14 saying only "DNT" is Luster Turlag's: in the
    lists, as a route made from it, and as a route of ours that says only "DNT"."""
    monkeypatch.setattr(area_names, "ASSOCIATIONS", {"bre": "DNT | Luster Turlag"})
    with psycopg.connect(role_dsn("stiflyt2_import")) as c:
        bre14 = c.execute("SELECT id, maintainers FROM source_index.route WHERE label = 'bre14'").fetchone()
        legs = c.execute("SELECT segment_id, maintainers FROM source_index.route_segment WHERE route_id = %s", (bre14[0],)).fetchall()
        c.execute("UPDATE source_index.route SET maintainers = '{DNT}' WHERE id = %s", (bre14[0],))
        c.execute("UPDATE source_index.route_segment SET maintainers = '{DNT}' WHERE route_id = %s", (bre14[0],))
        c.commit()
        try:
            assert bre14[0] in whose.params(c, "Luster  turlag")["home"] and bre14[0] not in whose.params(c, "DNT | Somebody")["home"]
            with psycopg.connect(role_dsn("stiflyt2_api")) as conn:
                made = routes.make(conn, bre14[0], "Whose Test")
                assert routes.detail(conn, made)["maintained_by"] == ["DNT | Luster Turlag"]
                routes.update(conn, made, None, "Whose Test", maintainers=["DNT"], everywhere=True)
                assert whose.looks_after(conn, [made], "Luster Turlag")[made]["ours"]
                assert not whose.looks_after(conn, [made], "DNT | Somebody")[made]["ours"]
                conn.rollback()
        finally:
            c.execute("UPDATE source_index.route SET maintainers = %s WHERE id = %s", (bre14[1], bre14[0]))
            for segment, said in legs:
                c.execute("UPDATE source_index.route_segment SET maintainers = %s WHERE route_id = %s AND segment_id = %s",
                          (said, bre14[0], segment))
            c.commit()
            whose._kept.clear()


def test_a_stretch_that_says_only_dnt_on_a_route_of_one_association_is_that_associations(loaded, monkeypatch):
    """Where the area is nobody's in particular, bre18 maintained by Luster Turlag but for one segment that says only
    "DNT": made, the route is Luster Turlag's, the stretch too, and no stretch says otherwise. So too where every
    segment says "DNT" beside Luster Turlag."""
    monkeypatch.setattr(area_names, "ASSOCIATIONS", {})
    with psycopg.connect(role_dsn("stiflyt2_import")) as c:
        bre18 = c.execute("SELECT id FROM source_index.route WHERE label = 'bre18'").fetchone()[0]
        legs = c.execute("""SELECT rs.segment_id, rs.maintainers FROM source_index.route_segment rs
                            JOIN source_index.trail_segment t ON t.id = rs.segment_id
                            WHERE rs.route_id = %s ORDER BY t.length_m""", (bre18,)).fetchall()      # the shortest first
        assert len(legs) >= 2
        c.execute("UPDATE source_index.route_segment SET maintainers = '{DNT | Luster Turlag}' WHERE route_id = %s", (bre18,))
        c.execute("UPDATE source_index.route_segment SET maintainers = '{DNT}' WHERE route_id = %s AND segment_id = %s",
                  (bre18, legs[0][0]))
        c.commit()
        try:
            with psycopg.connect(role_dsn("stiflyt2_api")) as conn:
                made = routes.make(conn, bre18, "Whose Test")
                assert routes.detail(conn, made)["maintained_by"] == ["DNT | Luster Turlag"]
                assert conn.execute("SELECT count(*) FROM core.route_leg WHERE route_id = %s AND maintainers IS NOT NULL",
                                    (made,)).fetchone()[0] == 0
                conn.rollback()
            # Said "DNT" for most of its length and Luster Turlag only for the shortest bit, it is Luster Turlag's.
            c.execute("UPDATE source_index.route_segment SET maintainers = '{DNT}' WHERE route_id = %s", (bre18,))
            c.execute("UPDATE source_index.route_segment SET maintainers = '{DNT | Luster Turlag}' WHERE route_id = %s "
                      "AND segment_id = %s", (bre18, legs[0][0]))
            c.commit()
            with psycopg.connect(role_dsn("stiflyt2_api")) as conn:
                made = routes.make(conn, bre18, "Whose Test")
                assert routes.detail(conn, made)["maintained_by"] == ["DNT | Luster Turlag"]
                conn.rollback()
            # Said "DNT" beside Luster Turlag all along, the route is Luster Turlag's.
            c.execute("UPDATE source_index.route_segment SET maintainers = '{DNT,DNT | Luster Turlag}' WHERE route_id = %s",
                      (bre18,))
            c.commit()
            with psycopg.connect(role_dsn("stiflyt2_api")) as conn:
                made = routes.make(conn, bre18, "Whose Test")
                assert routes.detail(conn, made)["maintained_by"] == ["DNT | Luster Turlag"]
                assert conn.execute("SELECT count(*) FROM core.route_leg WHERE route_id = %s AND maintainers IS NOT NULL",
                                    (made,)).fetchone()[0] == 0
                conn.rollback()
        finally:
            for segment, said in legs:
                c.execute("UPDATE source_index.route_segment SET maintainers = %s WHERE route_id = %s AND segment_id = %s",
                          (said, bre18, segment))
            c.commit()
            whose._kept.clear()
