"""Every route number of the country in one list (/rutenumre): what has each, for one who looks for a route or for a number,
and as a workbook. The rules of the numbers are in `numbers`; this only looks.

A row is a route of ours that is in use or withdrawn, or a number that no route of ours has: one that a route had before,
one that is kept back, and one that only Turrutebasen has (as the many near routes of Oslomarka).
"""
from __future__ import annotations

import io
from datetime import date

from stiflyt2 import seasons
from stiflyt2.domain import area_names, associations, numbers, routes
from stiflyt2.say import later, tx
from stiflyt2.sql import rows as _rows

# What a number can be, and how it is said. The first is what a person usually asks for.
STATES = {"in use": later("In use"), "discontinued": later("Discontinued"), "unpublished": later("Not published"), "sketch": later("A sketch"),
          "withdrawn": later("Withdrawn"), "before": later("An earlier number"), "kept back": later("Kept back"), "turrutebasen": later("Only in Turrutebasen")}
COLUMNS = (("code", later("Number"), 10), ("name", later("Name"), 38), ("from", later("From"), 26), ("to", later("To"), 26), ("km", later("Km"), 8),
           ("area_name", later("Area"), 28), ("who", later("Looked after by"), 36), ("season", later("Season"), 10), ("state", later("State"), 20),
           ("done", later("Gone through"), 13), ("look", later("What to look at in the line"), 48), ("note", later("Note"), 44), ("utno", later("Page on UT.no"), 42))
# Whether a person has yet to say that a route in use goes where its line does, the most pressing first: its line hangs
# together wrongly, somebody or a script has noted what is in doubt, or nobody has gone through it. A route gone through
# is none of these: whoever said so has seen its line.
LOOKS = ("broken", "noted", "new")
BROKEN = {"pieces": later("It is in pieces that do not meet"), "doubled": later("It goes a stretch twice, or has two ways between the same points"),
          "branched": later("It branches")}
SEASONS = {seasons.SUMMER: later("Summer"), seasons.WINTER: later("Winter")}


def listed(conn) -> list[dict]:
    """Every row, by number."""
    ours = _rows(conn, """
        SELECT r.id::text, r.code, r.name, r.status, r.reviewed AS done, r.season, r.maintainers, r.utno_id, r.discontinued_since AS since,
               r.discontinued_why AS why, r.unpublished_why, r.manual, r.sketch IS NOT NULL AS sketch, r.updated_at::date AS changed,
               (SELECT round(sum(v.length_m)) FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id
                JOIN core.edge_revision v ON v.id = e.current_revision_id WHERE l.route_id = r.id AND v.kind <> 'water')::int AS metres
        FROM core.route r WHERE r.status = 'active' OR (r.status = 'retired' AND r.code NOT LIKE '%%/%%')
        ORDER BY r.updated_at DESC, r.id""")
    # A withdrawn route whose number another has now is history, and says nothing of the number. Of more that were
    # withdrawn from one number, the latest says it.
    seen = {r["code"].lower() for r in ours if r["status"] == "active"}
    withdrawn = [r for r in ours if r["status"] == "retired" and not (r["code"].lower() in seen or seen.add(r["code"].lower()))]
    ours = [r for r in ours if r["status"] == "active"] + withdrawn
    graphs = routes._graphs(conn, [r["id"] for r in ours if r["status"] == "active"])
    place = dict(conn.execute("""SELECT n.id::text, p.name FROM core.node n JOIN core.place p ON p.id = n.place_id AND p.status = 'confirmed'
                                 WHERE n.id = ANY(%s::uuid[])""", ([n for g in graphs.values() for n in g["ends"]],)).fetchall())
    who = _associations(conn)
    told = []
    for r in ours:
        ends = [place.get(n) for n in graphs[r["id"]]["ends"]] if r["id"] in graphs else []
        shape = graphs[r["id"]]["shape"] if r["id"] in graphs else None
        # A round trip has no two ends to name; any other route in use should have.
        unnamed = r["id"] in graphs and shape != "loop" and not (len(ends) == 2 and all(ends))
        state = ("withdrawn" if r["status"] == "retired" else "sketch" if r["sketch"] else "discontinued" if r["since"]
                 else "unpublished" if r["unpublished_why"] else "in use")
        done = r["done"] and state == "in use"
        look = None if state != "in use" or done else "broken" if shape in BROKEN else "noted" if r["manual"] else "new"
        doubt = ". ".join(filter(None, (tx(BROKEN[shape]) if look == "broken" else None, r["manual"]))) if look else None
        note = r["why"] if r["since"] else r["unpublished_why"] if r["unpublished_why"] else None
        if "/" in r["code"]:
            note = tx("a piece, with no number of its own yet") + (f": {note}" if note else "")
        told.append(_row(r["code"], state, name=r["name"] or routes.named_after(shape, ends), ends=ends if shape == "line" and len(ends) == 2 else [], metres=r["metres"],
                         who=[who.get(m, m) for m in r["maintainers"]], season=r["season"], done=done, note=note, look=look, doubt=doubt or None, since=r["since"], utno=r["utno_id"], unnamed=unnamed,
                         open=r["code"] if r["status"] == "active" else None))
    known = {t["code"].lower() for t in told}
    for code, now in conn.execute("""
            SELECT DISTINCT ON (lower(a.value)) lower(a.value), r.code FROM core.alias a JOIN core.route r ON r.id = a.subject_id
            WHERE a.subject_type = 'route' AND a.kind = 'code' AND a.value NOT LIKE '%/%' ORDER BY lower(a.value), a.until DESC""").fetchall():
        if code not in known and numbers.parse(code):
            known.add(code)
            told.append(_row(code, "before", note=tx("now {0}", now), open=now))
    for k in _rows(conn, "SELECT code, why, reserved_by, reserved_at::date AS at FROM core.route_number WHERE route_id IS NULL AND released_at IS NULL"):
        if k["code"] not in known:
            known.add(k["code"])
            told.append(_row(k["code"], "kept back", note=f"{k['why']} ({k['reserved_by']})", since=k["at"]))
    for season in seasons.SEASONS:
        T = seasons.CANDIDATES[season]
        for t in _rows(conn, f"""
                SELECT lower(c.code) AS code, min(c.name) FILTER (WHERE c.name <> 'Ukjent') AS name, round(sum(c.length_m))::int AS metres,
                       array_agg(DISTINCT m) FILTER (WHERE m IS NOT NULL) AS maintainers
                FROM source_index.{T.route} c LEFT JOIN LATERAL unnest(c.maintainers) m ON true WHERE c.code ~* '^[a-z]{{3}}[1-9]' GROUP BY 1"""):
            if t["code"] not in known and numbers.parse(t["code"]):
                known.add(t["code"])
                told.append(_row(t["code"], "turrutebasen", name=t["name"], who=[who.get(m, m) for m in t["maintainers"] or []], season=season))
    return sorted(told, key=lambda t: (_order(t["code"]), t["code"]))


def _order(code: str) -> tuple:
    """By area, then by number: jot9 before jot10, and the pieces of a number after it."""
    found = numbers.parse(code.split("/")[0])
    return (0, *found) if found else (1, code[:3].lower(), 0, code, False)


def _row(code: str, state: str, *, name: str | None = None, ends: list | None = None, metres: int | None = None, who: list[str] | None = None,
         season: str | None = None, done: bool = False, note: str | None = None, since: date | None = None, utno: int | None = None,
         unnamed: bool = False, open: str | None = None, look: str | None = None, doubt: str | None = None) -> dict:
    area = code[:3].lower()
    start, end = (*(ends or []), None, None)[:2]
    if name and start and end and name.find(end) >= 0 and name.find(end) < name.find(start):
        start, end = end, start         # as its name has them
    who = set(who or [])
    return {"code": code, "area": area, "area_name": area_names.name(area), "name": name, "from": start, "to": end, "metres": metres,
            "who": sorted(who - {"DNT"} or who), "season": season or (seasons.of_code(code) if numbers.parse(code) else seasons.SUMMER), "state": state, "done": done,
            "note": note, "since": since and since.isoformat(), "utno": utno, "unnamed": unnamed, "open": open, "look": look, "doubt": doubt}


def _associations(conn) -> dict[str, str]:
    """What each maintainer's name, however it is spelt, is on DNT's list of its associations; the others less "DNT |".
    The index has it for the names Turrutebasen has; the few that only we have are held against the list here."""
    found = dict(conn.execute("SELECT name, association FROM source_index.maintainer").fetchall())
    more = [m for (m,) in conn.execute("""
        SELECT DISTINCT unnest(maintainers) FROM core.route WHERE status IN ('active', 'retired')
        UNION SELECT DISTINCT unnest(maintainers) FROM source_index.route UNION SELECT DISTINCT unnest(maintainers) FROM source_index.winter_route""") if m not in found]
    found.update(conn.execute(f"SELECT m, ({associations.names_sql()})[{associations.sql('m')}] FROM unnest(%s::text[]) m", (more,)).fetchall())
    return {m: listed or m.removeprefix("DNT | ").strip() for m, listed in found.items()}


def chosen(rows: list[dict], *, words: str | None = None, area: str | None = None, who: str | None = None, state: str | None = None,
           season: str | None = None, done: bool | None = None, unnamed: bool | None = None,
           look: str | None = None, order: str = "number") -> list[dict]:
    """The rows a person has asked for: those with every one of the words, in a number, a name, a place or an association.
    `unnamed`: a route of ours with an end that is at no place, so that it is not said from where or to where it goes.
    `look`: routes whose line a person has yet to confirm, of one of LOOKS or of any. `order`: "look" has the most
    pressing of these first, each kind by number."""
    wanted = (words or "").lower().split()

    def fits(r: dict) -> bool:
        if (area and r["area"] != area.lower()) or (who and who not in r["who"]) or (state and r["state"] != state) \
                or (season and r["season"] != season) or (done is not None and r["done"] != done) \
                or (unnamed is not None and r["unnamed"] != unnamed) or (look and (r["look"] is None if look == "any" else r["look"] != look)):
            return False
        said = " ".join(filter(None, (r["code"], r["name"], r["from"], r["to"], r["area_name"], *r["who"], r["note"], r["doubt"]))).lower()
        return all(w in said for w in wanted)

    found = [r for r in rows if fits(r)]
    return sorted(found, key=lambda r: LOOKS.index(r["look"]) if r["look"] else len(LOOKS)) if order == "look" else found


def workbook(rows: list[dict]) -> bytes:
    """The rows as an Excel list, with a filter on every column."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    book = Workbook()
    sheet = book.active
    sheet.title = tx("Route numbers")
    sheet.append([tx(heading) for _, heading, _ in COLUMNS])
    for i, (_, _, width) in enumerate(COLUMNS, start=1):
        cell = sheet.cell(row=1, column=i)
        cell.fill, cell.font, cell.alignment = PatternFill("solid", fgColor="1A3A5C"), Font(bold=True, color="FFFFFF"), Alignment(vertical="top")
        sheet.column_dimensions[get_column_letter(i)].width = width
    for r in rows:
        note = " ".join(filter(None, (r["note"], f"({r['since']})" if r["since"] else None)))
        utno = f"https://ut.no/rutebeskrivelse/{r['utno']}" if r["utno"] else None
        sheet.append([_plain(x) for x in (r["code"], r["name"], r["from"], r["to"])] + [round(r["metres"] / 1000, 1) if r["metres"] else None]
                     + [_plain(x) for x in (r["area_name"] or r["area"], "; ".join(r["who"]), tx(SEASONS[r["season"]]), tx(STATES[r["state"]]),
                                            (tx("Yes") if r["done"] else tx("No")) if r["state"] == "in use" else None,
                                            _plain(r["doubt"] or (tx("Nobody has gone through it") if r["look"] else None)), note, utno)])
        if utno:
            sheet.cell(row=sheet.max_row, column=len(COLUMNS)).hyperlink = utno
    sheet.freeze_panes = "B2"
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(COLUMNS))}{len(rows) + 1}"
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _plain(text: str | None) -> str | None:
    """A text that a spreadsheet does not take for a formula, whoever wrote it."""
    return f"'{text}" if text and text[0] in "=+-@" else text or None
