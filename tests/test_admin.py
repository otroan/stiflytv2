"""The admin page: who is let in, as what, and what has been changed. For one who has the feature `admin`; it shows
and changes nothing, and never shows a token."""
import psycopg
import pytest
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


def test_who_is_let_in_is_changed_from_the_page_by_one_with_admin_and_never_their_own(loaded, monkeypatch):
    """M8: the service changes `access` only through the owner's functions, which check the one asking."""
    import psycopg as pg
    from conftest import role_dsn
    from test_auth import Google

    from stiflyt2 import admin as admin_of
    from stiflyt2.api import auth

    ADMIN, KARI, PER = "boss@example.org", "kari@example.org", "per@example.org"
    with pg.connect(dbname=TEST_DB, autocommit=True) as owner:
        owner.execute("SET ROLE stiflyt2_owner")
        try:
            access.add(owner, ADMIN, "Bo Sjef", "editor", "test")
            access.grant(owner, ADMIN, "admin", True, "test")
            access.add(owner, PER, "Per Leser", "reader", "test")
            with pg.connect(role_dsn("stiflyt2_api")) as api:
                # The service may not write in access itself.
                with pytest.raises(pg.errors.InsufficientPrivilege), api.transaction():
                    api.execute("UPDATE access.person SET role = 'editor' WHERE email = %s", (PER,))
                admin_of.put_person(api, ADMIN, KARI, "Kari Nordmann", "operations")
                admin_of.set_feature(api, ADMIN, KARI, "issues", True)
                admin_of.set_feature(api, ADMIN, KARI, "signs", False)
                admin_of.set_limit(api, ADMIN, KARI, ["BRE", "jot"], ["DNT Oslo og omegn"])
                admin_of.put_person(api, ADMIN, KARI, "Kari Nordmann", "editor")
                api.commit()
                kari = access.resolved(api, access.Person("Kari Nordmann", "editor", KARI))
                assert "issues" in kari.features and "signs" not in kari.features
                assert kari.may_areas == frozenset({"bre", "jot"}) and kari.may_maintainers == frozenset({"DNT Oslo og omegn"})
                # Refused in words: one without admin; one's own; what is not there.
                with pytest.raises(access.Refused, match="only one with the feature admin"):
                    admin_of.set_feature(api, PER, KARI, "admin", True)
                with pytest.raises(access.Refused, match="not your own access"):
                    admin_of.set_feature(api, ADMIN, ADMIN, "admin", False)
                with pytest.raises(access.Refused, match="no such feature"):
                    admin_of.set_feature(api, ADMIN, KARI, "flying", True)
                with pytest.raises(access.Refused, match="no such role"):
                    admin_of.put_person(api, ADMIN, KARI, "Kari Nordmann", "pilot")
                with pytest.raises(access.Refused, match="name is another's"):
                    admin_of.put_person(api, ADMIN, KARI, "Per Leser", "editor")
                with pytest.raises(access.Refused, match="only one who signs in"):
                    admin_of.remove_person(api, None, KARI)
                admin_of.set_feature(api, ADMIN, KARI, "signs", None)
                admin_of.set_limit(api, ADMIN, KARI, [], [])
                api.commit()
                assert owner.execute("SELECT may_areas FROM access.person WHERE email = %s", (KARI,)).fetchone() == (None,)
                told = admin_of.access_changes(api)
                assert [c["what"] for c in told][:3] == ["limit", "feature", "person"] and told[0]["by_name"] == "Bo Sjef"

            # Over HTTP, as the page asks it, signed in as one with admin.
            monkeypatch.setattr(settings, "google_client_id", "client-id")
            monkeypatch.setattr(settings, "google_client_secret", "client-secret")
            monkeypatch.setattr(settings, "session_secret", "a secret for the tests only")
            monkeypatch.setattr(settings, "public_url", "https://testserver")
            monkeypatch.setattr(auth, "REMEMBER_S", 0)
            monkeypatch.setattr(auth, "google", lambda: Google(email=ADMIN, email_verified=True, name="B"))
            with TestClient(create_app(), base_url="https://testserver", follow_redirects=False) as client:
                client.get(f"{V1}/auth/login")
                client.get(f"{V1}/auth/callback")
                made = client.post(f"{V1}/admin/people", json={"email": "ny@example.org", "name": "Ny Person", "role": "reader"})
                assert made.status_code == 201, made.text
                assert client.put(f"{V1}/admin/people/ny@example.org/features/issues", json={"given": True}).status_code == 200
                assert client.patch(f"{V1}/admin/people/ny@example.org", json={"role": "operations"}).status_code == 200
                own = client.put(f"{V1}/admin/people/{ADMIN}/features/admin", json={"given": False})
                assert own.status_code == 403 and "own access" in own.json()["detail"]
                listed = {p["email"]: p for p in client.get(f"{V1}/admin").json()["people"]}
                assert listed["ny@example.org"]["role"] == "operations" and listed["ny@example.org"]["given"] == ["issues"]
                assert client.delete(f"{V1}/admin/people/ny@example.org").status_code == 200
                assert "ny@example.org" not in {p["email"] for p in client.get(f"{V1}/admin").json()["people"]}
                assert client.get(f"{V1}/admin/access-changes").json()[0]["what"] == "removed"
        finally:
            owner.execute("DELETE FROM access.person WHERE email LIKE '%@example.org'")
            owner.execute("DELETE FROM access.change_log")
