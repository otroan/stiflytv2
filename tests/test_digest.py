"""The morning e-mail (the feature `digest`): what others said on the routes of one's areas, and notices there that end
within a week; switched on by each for themselves, sent once, and told again tomorrow when it could not be sent."""
import datetime as dt

import psycopg
from conftest import TEST_DB
from test_auth import KARI, PER, Google, owner, signed  # noqa: F401  (the fixtures, signed in as in the auth tests)

from stiflyt2 import access, digest
from stiflyt2.api import auth
from stiflyt2.api.auth import Author
from stiflyt2.config import settings
from stiflyt2.domain import routes
from stiflyt2.ops import issues

V1 = "/api/v1"


def candidate(conn, label):
    return conn.execute("SELECT id FROM source_index.route WHERE label = %s", (label,)).fetchone()[0]


def test_the_morning_e_mail_tells_what_others_said_and_what_ends_once(loaded, monkeypatch):
    monkeypatch.setattr(settings, "public_url", "https://stiflyt.example")
    sent = []
    with psycopg.connect(dbname=TEST_DB) as conn:          # one transaction, taken back at the end
        conn.execute("SET ROLE stiflyt2_owner")
        try:
            access.set_state(conn, "digest", "all", "test")                    # as migration 0041 leaves it
            access.add(conn, KARI, "Kari Nordmann", "operations", "test")
            access.grant(conn, KARI, "issues", True, "test")
            access.add(conn, PER, "Per Leser", "reader", "test")            # has the e-mail, may not see issues
            kari, per = access.person(conn, KARI), access.person(conn, PER)
            assert kari.has("digest") and per.has("digest") and not per.has("issues")
            assert access.profile(conn, kari)["digest"] is False             # off until one says otherwise
            for who in (kari, per):
                access.set_profile(conn, who, ["bre"], None)
                assert access.set_digest(conn, who, True)["digest"] is True
            # Switched on a day ago: what is said in this transaction (now()) is after it.
            conn.execute("UPDATE access.profile SET digest_since = now() - interval '1 day' WHERE who IN (%s, %s)", (KARI, PER))
            route = routes.make(conn, candidate(conn, "bre18"), "Test Editor")
            today = dt.datetime.now(digest.HERE).date()
            other, herself = Author("Ola Hansen"), Author("Kari Nordmann")
            issues.report(conn, other, route=route, kind="clearing", text="A birch across the path", about="route")
            issues.report(conn, other, route=route, kind="closed", text="The bridge is out", about="route",
                          valid_until=today + dt.timedelta(days=30))
            issues.report(conn, herself, route=route, kind="wet", text="Bog she said herself", about="route")
            issues.report(conn, herself, route=route, kind="warning", text="Wasps by the hut", about="route",
                          valid_until=today + dt.timedelta(days=digest.ENDING_DAYS))
            issues.report(conn, other, route=route, kind="other", text="Elsewhere", about="route")
            conn.execute("UPDATE ops.entry SET area = 'jot' WHERE text = 'Elsewhere'")      # not her area

            now = dt.datetime.now(dt.UTC) + dt.timedelta(minutes=1)
            assert digest.run(conn, now, dry=True, send=lambda *a: sent.append(a)) == [
                "Kari Nordmann: would be sent «Stiflyt: 2 nye saker og oppslag og 1 oppslag som snart går ut»",
                "Per Leser: nothing new"]
            assert not sent
            said = digest.run(conn, now, send=lambda *a: sent.append(a))
            assert said[0].startswith("Kari Nordmann: sent") and said[1] == "Per Leser: nothing new"
            (to, subject, text), = sent
            assert to == KARI and subject == "Stiflyt: 2 nye saker og oppslag og 1 oppslag som snart går ut"
            assert text.startswith("Hei Kari,\n\nNytt på rutene i områdene dine (bre) siden ")
            assert "rydding: A birch across the path" in text and "stengt: The bridge is out" in text
            assert "The bridge is out" in text and "Meldt av Ola Hansen" in text
            assert "Bog she said herself" not in text and "Elsewhere" not in text            # her own; not her area
            ends = text.index("Oppslag som går ut innen en uke")
            assert "Wasps by the hut" in text[ends:] and "Wasps by the hut" not in text[:ends]
            assert "https://stiflyt.example/?area=bre&view=issues&issue=" in text
            # Once: the next morning nothing is new, and the notice is not told again.
            assert conn.execute("SELECT digest_since FROM access.profile WHERE who = %s", (KARI,)).fetchone()[0] == now
            assert digest.run(conn, now + dt.timedelta(days=1), send=lambda *a: sent.append(a)) == [
                "Kari Nordmann: nothing new", "Per Leser: nothing new"]
            assert len(sent) == 1

            # One that cannot be sent is told the next morning.
            issues.report(conn, other, route=route, kind="sign", text="The post has fallen", about="route")
            conn.execute("UPDATE access.profile SET digest_since = now() - interval '1 hour' WHERE who = %s", (KARI,))
            def fails(*_):
                raise OSError("the server said no")
            assert digest.run(conn, now, send=fails)[0] == "Kari Nordmann: not sent (the server said no); told tomorrow"
            assert digest.run(conn, now, send=lambda *a: sent.append(a))[0].startswith("Kari Nordmann: sent")
            assert "The post has fallen" in sent[-1][2]

            # Off, nothing comes; one without areas is told so on the page, and is sent nothing.
            access.set_digest(conn, kari, False)
            access.set_profile(conn, per, [], None)
            assert digest.run(conn, now + dt.timedelta(days=2), send=lambda *a: sent.append(a)) == ["Per Leser: nothing new"]
            assert digest.preview(conn, kari, now)["on"] is False
        finally:
            conn.rollback()


def test_each_switches_it_on_for_themselves_in_the_pages(signed, owner, monkeypatch):  # noqa: F811
    access.set_state(owner, "digest", "all", "test")
    access.add(owner, KARI, "Kari Nordmann", "operations", "test")
    monkeypatch.setattr(auth, "google", lambda: Google(email=KARI, email_verified=True, name="K"))
    signed.get(f"{V1}/auth/login")
    signed.get(f"{V1}/auth/callback")
    me = signed.get(f"{V1}/auth/me").json()
    assert "digest" in me["features"] and me["profile"]["digest"] is False
    on = signed.put(f"{V1}/profile/digest", json={"on": True})
    assert on.status_code == 200 and on.json()["digest"] is True, on.text
    assert signed.get(f"{V1}/profile/digest").json()["on"] is True
    assert signed.put(f"{V1}/profile/digest", json={"on": False}).json()["digest"] is False
    # The menu has the switch.
    assert "function morningMail" in signed.get("/static/common.js").text
    owner.execute("DELETE FROM access.profile WHERE who = %s", (KARI,))
