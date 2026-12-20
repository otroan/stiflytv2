"""The admin page: who is let in, as what, and what has been changed. For one who has the feature `admin`; it shows
and changes nothing, and never shows a token."""
import psycopg
from conftest import TEST_DB
from fastapi.testclient import TestClient

from stiflyt2 import access, feedback
from stiflyt2.api.app import create_app
from stiflyt2.config import settings

AUTHOR = "Test Editor"
V1 = "/api/v1"
PAGE = {"X-Stiflyt-Through": "viewer"}


def test_who_is_let_in_and_what_has_been_changed(loaded, monkeypatch):
    monkeypatch.setattr(settings, "editor", AUTHOR)
    with psycopg.connect(dbname=TEST_DB, autocommit=True) as owner, TestClient(create_app()) as client:
        owner.execute("SET ROLE stiflyt2_owner")
        try:
            access.add(owner, "kari@example.org", "Kari Nordmann", "operations", "test")
            access.grant(owner, "kari@example.org", "issues", True, "test")
            access.limit(owner, "kari@example.org", ["bre"], None)
            token = access.new_token(owner, "kari@example.org", "mcp", "Kari's assistant")
            owner.execute("""INSERT INTO history.event (changeset_id, author, type, subject_type, subject_id, through)
                             SELECT gen_random_uuid(), 'Kari Nordmann', 'place.updated', 'place', gen_random_uuid(), 'mcp'""")  # history is append-only: it stays
            feedback.record(owner, "reported", "mcp", "report_gap", "Could not carry the end to the hut", who="Kari Nordmann")

            # Given to nobody until it is said.
            assert client.get("/admin").status_code == 200
            assert client.get(f"{V1}/admin", headers=PAGE).status_code == 403
            access.set_state(owner, "admin", "all", "test")
            told = client.get(f"{V1}/admin", headers=PAGE)
            assert told.status_code == 200 and token not in told.text and access._digest(token) not in told.text
            kari = next(p for p in told.json()["people"] if p["email"] == "kari@example.org")
            assert kari["role"] == "operations" and kari["given"] == ["issues"] and "issues" in kari["features"]
            assert kari["may_areas"] == ["bre"] and kari["tokens"] == [{"through": "mcp", "label": "Kari's assistant", "last_used_at": None}]
            assert kari["changes"] == 1 and kari["changes_30_days"] == 1
            assert kari["changes_what"][:2] == ["signs", "issues"] and "routes" not in kari["changes_what"]   # operations
            access.add(owner, "les@example.org", "Les Leser", "reader", "test")
            access.grant(owner, "les@example.org", "issues", True, "test")
            les = next(p for p in client.get(f"{V1}/admin", headers=PAGE).json()["people"] if p["email"] == "les@example.org")
            assert les["changes_what"] == [] and "issues" in les["features"]          # may look at issues, change nothing
            assert {r["name"] for r in told.json()["roles"]} >= {"reader", "operations", "editor"}
            assert next(f for f in told.json()["features"] if f["key"] == "admin")["state"] == "all"
            changed = client.get(f"{V1}/admin/changes", params={"days": 7}, headers=PAGE).json()
            ours = next(g for g in changed if g["author"] == "Kari Nordmann")
            assert ours["events"] == 1 and ours["through"] == ["mcp"] and ours["kinds"] == {"place.updated": 1} and ours["places"] == 1
            assert client.get(f"{V1}/admin/changes", params={"days": 0}, headers=PAGE).status_code == 422
            night = client.get(f"{V1}/admin/nightly", headers=PAGE).json()
            assert {"checked_at", "copied_at", "warnings", "sources"} <= set(night)       # in the tests nothing runs at night
            assert "the nightly check is not running" in " ".join(night["warnings"])
            waiting = client.get(f"{V1}/admin/kartverket", headers=PAGE).json()
            assert set(waiting["seasons"]) == {"summer", "winter"} and waiting["seasons"]["summer"]["layer"]
            assert all(isinstance(n, int) for n in waiting["seasons"]["summer"]["kinds"].values())
            kept = client.get(f"{V1}/admin/storage", headers=PAGE).json()
            assert kept["disk"]["free"] > 0 and kept["database"] > 0 and "files" in kept
            said = client.get(f"{V1}/admin/reported", headers=PAGE).json()
            assert "Could not carry the end to the hut" in [g["message"] for g in said]
        finally:
            owner.execute("DELETE FROM access.feature WHERE key = 'admin'")
            owner.execute("DELETE FROM feedback.entry WHERE who = 'Kari Nordmann'")
            access.remove(owner, "kari@example.org")
            if owner.execute("SELECT 1 FROM access.person WHERE email = 'les@example.org'").fetchone():
                access.remove(owner, "les@example.org")
