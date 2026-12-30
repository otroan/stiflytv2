"""A page names each script and style of the tool's own by what is in it: the browser keeps them till they change, and
is told when the page itself is as it had it."""
import re

import pytest
from fastapi.testclient import TestClient

from stiflyt2.api import pages
from stiflyt2.api.app import create_app
from stiflyt2.config import settings

PAGE = {"X-Stiflyt-Through": "viewer"}


@pytest.fixture
def client(loaded, monkeypatch):
    monkeypatch.setattr(settings, "editor", "Test Editor")
    with TestClient(create_app()) as c:
        yield c


def test_a_script_is_addressed_by_what_is_in_it(tmp_path, monkeypatch):
    monkeypatch.setattr(pages, "STATIC", tmp_path)
    (tmp_path / "a.js").write_text("let a = 1;")
    html = '<script src="/static/a.js"></script><link href="/static/gone.css"><script src="https://elsewhere/x.js">'
    first = pages.marked(html)
    assert re.search(r'src="/static/a\.js\?v=[0-9a-f]{12}"', first)
    assert 'href="/static/gone.css"' in first and 'src="https://elsewhere/x.js"' in first    # as they were
    assert pages.marked(html) == first                                   # the same while the file is
    (tmp_path / "a.js").write_text("let a = 22;")
    assert pages.marked(html) != first                                   # another address when it changes


def test_the_pages_load_what_is_kept_and_answer_unchanged(client):
    for at in ("/", "/ruter", "/om", "/hjelp", "/kom-i-gang"):
        page = client.get(at, headers=PAGE)
        assert page.status_code == 200 and page.headers["cache-control"] == "no-cache"
        loaded = re.findall(r'(?:src|href)="(/static/[^"]+)"', page.text)
        assert loaded and all("?v=" in src for src in loaded), at
        # Nothing of the pages is fetched from elsewhere: the fonts are the tool's own.
        assert "fonts.googleapis" not in page.text and "demotiles" not in page.text
        again = client.get(at, headers={**PAGE, "If-None-Match": page.headers["etag"]})
        assert again.status_code == 304 and not again.content
    script = next(src for src in re.findall(r'src="(/static/[^"]+)"', client.get("/", headers=PAGE).text)
                  if "common.js" in src)
    assert client.get(script, headers=PAGE).headers["cache-control"] == pages.KEPT
    # Asked for without its mark (by a script, or the field app), it is asked about every time.
    assert client.get("/static/common.js", headers=PAGE).headers["cache-control"] == "no-cache"
    # Every page's menu offers to say what is wrong; the front page tells its faults (one way for every page, with what
    # the content security policy stops); photos and tracks have an age.
    common, page = client.get("/static/common.js", headers=PAGE).text, client.get("/static/front/page.js", headers=PAGE).text
    assert "function tellWhatIsWrong" in common and "/kom-i-gang" in common
    assert "function watchFaults" in common and "securitypolicyviolation" in common
    assert "watchFaults(" in page and "function ageChoice" in page
    assert "Kom i gang" in client.get("/kom-i-gang", headers={**PAGE, "X-Stiflyt-Lang": "nb"}).text
    assert "Getting started" in client.get("/kom-i-gang", headers={**PAGE, "X-Stiflyt-Lang": "en"}).text
    # The map's labels and the fonts are there.
    assert client.get("/static/vendor/glyphs-1/Open Sans Semibold/0-255.pbf", headers=PAGE).status_code == 200
    assert client.get("/static/vendor/barlow-1/barlow.css", headers=PAGE).status_code == 200


def test_the_logo_of_every_page_leads_to_the_front_page_and_no_link_of_its_own_does(client):
    """The way back to the front page is the logo, on every page and in both languages: no link of its own for it."""
    for at in ("/", "/ruter", "/om", "/hjelp", "/kom-i-gang", "/guide", "/bok", "/admin", "/nett", "/rutenumre"):
        for lang in ("en", "nb"):
            html = client.get(at, headers={**PAGE, "X-Stiflyt-Lang": lang}).text
            assert re.search(r'<a class="(plate|home)" href="/"', html), (at, lang)
            assert not re.search(r'<nav[^>]*>(<a [^>]*>[^<]*</a>)*<a href="/">(Front page|Forsiden)</a>', html), (at, lang)
            assert "‹ Front page" not in html, (at, lang)
