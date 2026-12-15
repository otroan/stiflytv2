"""The guidebooks the routes were described in, page by page: the feature `books`."""
import io

import psycopg
import pytest
from conftest import TEST_DB, role_dsn
from fastapi.testclient import TestClient
from PIL import Image
from test_mcp import call, rpc

from stiflyt2 import access
from stiflyt2.api.app import create_app
from stiflyt2.config import settings
from stiflyt2.domain.places import Invalid, NotFound
from stiflyt2.ops import books

V1 = "/api/v1/books"


def jpeg(colour) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (60, 90), colour).save(out, "JPEG")
    return out.getvalue()


def scanned(file, pictures, labels):
    """A PDF as the National Library's scans come: a picture of each page, and the number printed on it as the
    page's label (`labels`: (page index, label entry) where the numbering changes)."""
    body, offsets = io.BytesIO(), {}
    body.write(b"%PDF-1.4\n")

    def obj(num, head, stream=None):
        offsets[num] = body.tell()
        body.write(b"%d 0 obj\n" % num + head)
        body.write(b"\nstream\n" + stream + b"\nendstream\nendobj\n" if stream is not None else b"\nendobj\n")

    kids = []
    for i, data in enumerate(pictures):
        img, content, page = 3 + 3 * i, 4 + 3 * i, 5 + 3 * i
        obj(img, b"<< /Type /XObject /Subtype /Image /Width 60 /Height 90 /ColorSpace /DeviceRGB /BitsPerComponent 8 "
                 b"/Filter /DCTDecode /Length %d >>" % len(data), data)
        draw = b"q 60 0 0 90 0 0 cm /Im0 Do Q"
        obj(content, b"<< /Length %d >>" % len(draw), draw)
        obj(page, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 60 90] /Resources << /XObject << /Im0 %d 0 R >> >> "
                  b"/Contents %d 0 R >>" % (img, content))
        kids.append(b"%d 0 R" % page)
    obj(2, b"<< /Type /Pages /Count %d /Kids [%s] >>" % (len(kids), b" ".join(kids)))
    obj(1, b"<< /Type /Catalog /Pages 2 0 R /PageLabels << /Nums [%s] >> >>" % b" ".join(b"%d %s" % x for x in labels))
    xref, size = body.tell(), max(offsets) + 1
    body.write(b"xref\n0 %d\n0000000000 65535 f \n" % size + b"".join(b"%010d 00000 n \n" % offsets[n] for n in range(1, size)))
    body.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (size, xref))
    file.write_bytes(body.getvalue())
    return file


PICTURES = [jpeg((200, 30, 30)), jpeg((30, 200, 30)), jpeg((30, 30, 200))]
TEXTS = ["Til fots i Norge", "Rondane. Fra Rondvassbu over Bjørnhollia til hyttene i Dørålen.",
         "Breheimen. Fra Sota sæter langs Sotaelva."]


@pytest.fixture
def conn(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "books_dir", tmp_path / "books")
    monkeypatch.setattr(settings, "s3_bucket", "")
    with psycopg.connect(role_dsn("stiflyt2_api"), autocommit=True) as c:
        yield c
    with psycopg.connect(dbname=TEST_DB, autocommit=True) as owner:
        owner.execute("SET ROLE stiflyt2_owner")
        owner.execute("DELETE FROM ops.book")


@pytest.fixture
def pdf(tmp_path):
    return scanned(tmp_path / "scan.pdf", PICTURES, [(0, b"<< /P (Omslag) >>"), (1, b"<< /S /D /St 1 >>")])


def test_a_book_is_kept_with_the_number_printed_on_each_page_and_what_was_read_from_it(conn, pdf):
    added = books.add(conn, pdf, "Til fots i Norge", 2000, texts=TEXTS, whence="nb.no", claims="til_fots_i_norge")
    assert added == {"key": "til-fots-i-norge-2000", "pages": 3, "read": 3}
    assert books.path("til-fots-i-norge-2000").read_bytes() == pdf.read_bytes()
    assert [(b["edition"], b["pages"], b["pages_read"]) for b in books.listing(conn)] == [(2000, 3, 3)]
    assert books.book(conn, claims="til_fots_i_norge")["key"] == "til-fots-i-norge-2000"
    # A page by the number printed on it: the cover has none, and stands for itself.
    shown = books.page(conn, "til-fots-i-norge-2000", "1")
    assert (shown["seq"], shown["before"], shown["after"], shown["text"]) == (2, "Omslag", "2", TEXTS[1])
    assert books.page(conn, "til-fots-i-norge-2000", seq=3)["after_seq"] is None
    with pytest.raises(NotFound, match="no page 9"):
        books.page(conn, "til-fots-i-norge-2000", "9")
    # The page as it was scanned: the picture as it is in the PDF.
    assert books.scan("til-fots-i-norge-2000", 2) == (PICTURES[1], "image/jpeg")
    with pytest.raises(NotFound, match="no such page"):
        books.scan("til-fots-i-norge-2000", 4)
    # Searched in Norwegian: the word where it stands.
    hit = books.search(conn, "Rondvassbu")
    assert [(h["seq"], h["label"]) for h in hit] == [(2, "1")] and "«Rondvassbu»" in hit[0]["said"]
    assert books.search(conn, '"Sota sæter"')[0]["label"] == "2"
    assert books.search(conn, "Rondvassbu", key="nothing-1999") == []
    # Added again, its texts are put in anew; the number of texts must be that of the pages.
    books.add(conn, pdf, "Til fots i Norge", 2000, texts=["", "Lest på nytt.", ""])
    assert books.page(conn, "til-fots-i-norge-2000", "1")["text"] == "Lest på nytt."
    assert len(books.listing(conn)) == 1
    with pytest.raises(Invalid, match="3 pages and 2 texts"):
        books.add(conn, pdf, "Til fots i Norge", 2000, texts=["a", "b"])
    # A long title has a short key of its own.
    other = scanned(pdf.with_name("other.pdf"), PICTURES[:2], [(0, b"<< /S /D /St 1 >>")])
    assert books.add(conn, other, "Til fots 1: Fjellruter i Syd-Norge", 1935, key="til-fots-1-1935")["key"] == "til-fots-1-1935"
    assert books.book(conn, "til-fots-1-1935")["series"] == "Til fots 1: Fjellruter i Syd-Norge"
    with pytest.raises(Invalid, match="small letters"):
        books.add(conn, other, "Til fots", 1924, key="Til fots")


def test_the_books_are_a_feature_of_their_own_in_the_pages_and_for_an_assistant(conn, pdf, monkeypatch):
    monkeypatch.setattr(settings, "editor", "Test Editor")
    books.add(conn, pdf, "Til fots i Norge", 2000, texts=TEXTS, claims="til_fots_i_norge")
    with psycopg.connect(dbname=TEST_DB, autocommit=True) as owner, TestClient(create_app()) as client:
        owner.execute("SET ROLE stiflyt2_owner")
        try:
            no = client.get(V1)
            assert (no.status_code, no.json()["detail"]) == (403, "that is not switched on for you: ask to be given the feature `books`")
            assert "book_page" not in {t["name"] for t in rpc(client, "tools/list")["result"]["tools"]}

            access.set_state(owner, "books", "all", "test")
            assert [b["key"] for b in client.get(V1).json()] == ["til-fots-i-norge-2000"]
            page = client.get(f"{V1}/til-fots-i-norge-2000/pages/1").json()
            assert (page["seq"], page["series"], page["edition"]) == (2, "Til fots i Norge", 2000)
            scan = client.get(f"{V1}/til-fots-i-norge-2000/scans/2.jpg")
            assert scan.content == PICTURES[1] and scan.headers["content-type"] == "image/jpeg"
            assert client.get(f"{V1}/til-fots-i-norge-2000/scans/7.jpg").status_code == 404
            assert client.get(f"{V1}/search", params={"q": "Bjørnhollia"}).json()[0]["seq"] == 2
            assert client.get(f"{V1}/find", params={"claims": "til_fots_i_norge", "edition": 2000}).json()["key"] == "til-fots-i-norge-2000"
            assert client.get("/bok").status_code == 200
            said, refused = call(client, "book_page", page="1", edition=2000)
            assert not refused and said["text"] == TEXTS[1] and said["scan"] == "/bok?b=til-fots-i-norge-2000&s=1"
            said, refused = call(client, "book_page", page="1", turn=1)
            assert not refused and said["label"] == "2"
            said, refused = call(client, "search_books", words="Sotaelva")
            assert not refused and said["count"] == 1 and said["pages"][0]["book"] == "til-fots-i-norge-2000"
            assert said["books"] == [{"key": "til-fots-i-norge-2000", "series": "Til fots i Norge", "edition": 2000}]
            said, refused = call(client, "book_page", page="2", book="til-fots-i-norge-2000")
            assert not refused and said["seq"] == 3
        finally:
            owner.execute("DELETE FROM access.feature WHERE key = 'books'")
