"""A strip of Sweden and Finland along the border, for the planner to walk on to where a route over it leads."""
import math

import psycopg
from conftest import TEST_DB

from stiflyt2.ops import neighbours, walknet

POLY = """norway
1
   10.0   60.0
   10.2   60.0
   10.2   60.1
   10.0   60.1
END
!1
   10.05   60.03
   10.10   60.03
   10.10   60.06
END
2
   11.0   61.0
   11.1   61.0
   11.1   61.1
END
END
"""


def test_norways_outline_is_read_from_geofabriks_polygon_file():
    wkt = neighbours.outline_wkt(POLY)
    assert wkt.startswith("MULTIPOLYGON(((10.0 60.0, 10.2 60.0") and wkt.count("((") == 2
    assert "(10.05 60.03, 10.1 60.03, 10.1 60.06, 10.05 60.03)" in wkt       # the hole, closed, in the first polygon
    assert "(11.0 61.0, 11.1 61.0, 11.1 61.1, 11.0 61.0)" in wkt              # a ring is closed where the file is not


def test_the_strip_is_the_cells_within_so_far_of_the_outline(loaded):
    with psycopg.connect(dbname=TEST_DB) as conn:
        within = neighbours.cells(conn, neighbours.outline_wkt(POLY), km=5)
    cell = lambda lon, lat: (math.floor(lon / neighbours.CELL[0]), math.floor(lat / neighbours.CELL[1]))  # noqa: E731
    assert cell(10.1, 60.05) in within and cell(10.25, 60.05) in within          # inside, and 2.8 km east of it
    assert cell(10.5, 60.05) not in within and cell(12.0, 62.0) not in within     # 16 km off, and far off


def _xml(path, nodes, ways):
    """An extract with nodes of our own numbers: {id: (lon, lat, tags)}, and ways [(id, [node ids], tags)]."""
    def tagged(tags):
        return "".join(f'<tag k="{k}" v="{v}"/>' for k, v in tags.items())
    out = ['<?xml version="1.0" encoding="UTF-8"?>\n<osm version="0.6" generator="test">']
    out += [f'  <node id="{i}" lon="{lon}" lat="{lat}" version="1">{tagged(tags)}</node>'
            for i, (lon, lat, tags) in sorted(nodes.items())]
    out += [f'  <way id="{i}" version="1">' + "".join(f'<nd ref="{n}"/>' for n in refs) + tagged(tags) + "</way>"
            for i, refs, tags in ways]
    out.append("</osm>\n")
    path.write_text("\n".join(out))
    return path


def test_a_neighbours_strip_is_cut_and_walked_on_from_norway(loaded, tmp_path):
    """A path in Norway goes on over the border to a hut. The neighbour's extract has the path on from the
    border, a road far off, and the hut; the strip has what is near, and the network joins the two at the node
    they share."""
    import osmium

    border, over, hut, far = (7.46, 61.70), (7.50, 61.71), (7.505, 61.712), (9.0, 63.0)
    norway = _xml(tmp_path / "norway.osm", {1: (7.42, 61.69, {}), 2: (*border, {})},
                  [(101, [1, 2], {"highway": "path", "name": "Til grensa"})])
    sweden = _xml(tmp_path / "sweden.osm",
                  {2: (*border, {}), 3: (*over, {}), 4: (*hut, {"tourism": "wilderness_hut", "name": "Grensestugan"}),
                   5: (*far, {}), 6: (far[0] + 0.01, far[1], {}), 7: (over[0], over[1] + 0.001, {})},
                  [(201, [2, 7, 3], {"highway": "path", "name": "Over grensa"}),
                   (202, [5, 6], {"highway": "residential"}),
                   (203, [3, 7], {"building": "yes"})])
    within = {(math.floor(lon / neighbours.CELL[0]), math.floor(lat / neighbours.CELL[1]))
              for lon, lat in (border, over, hut)}
    cut = tmp_path / "sweden-strip.osm.pbf"
    assert neighbours.strip(sweden, within, cut) == {"ways": 1, "nodes": 1}
    kept = {(o.type_str(), o.id) for o in osmium.FileProcessor(str(cut))}
    # The path on and its nodes, the hut; not the road far off, nor what has none of the keys read.
    assert kept == {("w", 201), ("n", 2), ("n", 3), ("n", 4), ("n", 7)}

    # Norway's outline: everything west of the border point, as Kartverket's counties would give it.
    inside = '{"type": "Polygon", "coordinates": [[[%f, %f], [%f, %f], [%f, %f], [%f, %f], [%f, %f]]]}'
    with psycopg.connect(dbname=TEST_DB) as owner:
        owner.execute("SET ROLE stiflyt2_owner")
        x0, y0, x1, y1 = owner.execute("""SELECT ST_X(a), ST_Y(a), ST_X(b), ST_Y(b) FROM
            (SELECT ST_Transform(ST_SetSRID(ST_MakePoint(7.3, 61.6), 4326), 25833) a,
                    ST_Transform(ST_SetSRID(ST_MakePoint(7.465, 61.75), 4326), 25833) b) p""").fetchone()
        outline = inside % (x0, y0, x1, y0, x1, y1, x0, y1, x0, y0)
        counts = walknet.build(owner, [norway, cut], neighbours.stamp("aaa", {"sweden": "bbb"}), border=[outline])
        assert counts["huts"] == 1 and counts["abroad_km"] >= 1
        assert dict(owner.execute("SELECT osm_id, abroad FROM walk.edge WHERE osm_id IN (101, 201)").fetchall()) == {
            101: False, 201: True}
        assert owner.execute("SELECT count(*) FROM walk.border").fetchone()[0] >= 1
        # The ways abroad are lines a route may be laid on; none inside Norway is.
        from stiflyt2.domain import routes
        laid_on = {source for (source,) in owner.execute(f"SELECT DISTINCT source FROM {routes.mapped_lines(owner)} m")}
        assert "osm" in laid_on
        assert owner.execute(f"SELECT count(*) FROM {routes.mapped_lines(owner)} m WHERE m.source = 'osm' "
                             "AND m.id LIKE '101:%'").fetchone()[0] == 0
        # A way that crosses the border is a line to lay on only for its part abroad.
        inside, outside = owner.execute(f"""SELECT sum(ST_Length(ST_Intersection(m.geom, b.geom))), sum(ST_Length(m.geom))
                                            FROM {routes.mapped_lines(owner)} m, walk.border b WHERE m.source = 'osm'""").fetchone()
        assert outside > 100 and inside < 1
        joined = owner.execute("""SELECT a.source, a.target, b.source, b.target FROM walk.edge a, walk.edge b
                                  WHERE a.osm_id = 101 AND b.osm_id = 201""").fetchone()
        assert joined and {joined[0], joined[1]} & {joined[2], joined[3]} == {2}
        assert owner.execute("SELECT name FROM walk.hut").fetchall() == [("Grensestugan",)]
        said = walknet.built(owner)["extract_md5"]
    assert said == "aaa+sweden:bbb+" + neighbours.STRIP and neighbours.norway_of(said) == "aaa"
    # A way in both extracts is one stretch, not two; built without an outline, the one there was is kept.
    with psycopg.connect(dbname=TEST_DB) as owner:
        owner.execute("SET ROLE stiflyt2_owner")
        walknet.build(owner, [norway, norway], "aaa")
        assert owner.execute("SELECT count(*) FROM walk.edge WHERE osm_id = 101").fetchone()[0] == 1
        assert owner.execute("SELECT count(*) FROM walk.border").fetchone()[0] >= 1
        owner.execute("DELETE FROM walk.border")
        owner.commit()
