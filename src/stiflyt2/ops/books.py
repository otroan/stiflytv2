"""The guidebooks the routes were described in, page by page: the feature `books` (import migration 0037).

«Til fots i Norge», DNT's guide to the marked routes, came in editions, each describing the routes as they were
then. What an edition says of a route is kept beside the route, read from a scan (`routes.from_the_book`, one for
each edition). Here are the scans themselves: one may read the page a route's text came from, turn to the pages
around it, and search every page of every edition. With several editions, a route's history can be read: when it
came, what it was called, where it went, when it went. The 2005 edition numbers the routes as we do and is the
authority on route numbers: it may be used for the routes. The older editions number them otherwise and are history:
no route is laid out, moved, renamed or numbered from them (ADR-011).

- A book is a scan of one edition, as a PDF (as the National Library of Norway gives it: a picture of each page,
  and the number printed on it as the page's label). It is kept once, on this disk (`settings.books_dir`), under
  a key of its own (til-fots-i-norge-2005); the bucket has its copy off the server.
- Each page has its label and its text, read from the picture (OCR): a word may be misread. The text is searched
  with PostgreSQL's Norwegian stemming.
- A page is shown as the picture it was scanned as, taken from the PDF as it is asked for.

Books are few (four or five editions) and added by hand (`add`), not from the pages. Only those given the feature
see them: the scans are DNT's own books, for DNT's own use.
"""
from __future__ import annotations

import hashlib
import io
import re
import shutil
import threading
from functools import lru_cache
from pathlib import Path

from psycopg.rows import dict_row

from stiflyt2 import features, filestore
from stiflyt2.config import settings
from stiflyt2.domain.places import Invalid, NotFound
from stiflyt2.say import tx

features.feature("books", "read the guidebooks the routes were described in, page by page, and search them",
                 "ask to be given the feature `books`")

HITS = 20               # pages found by a search, at most


def key_of(series: str, edition: int) -> str:
    """The key of an edition of a book: its series in small letters and dashes, and the year."""
    slug = re.sub(r"[^a-z0-9]+", "-", series.lower().replace("æ", "ae").replace("ø", "o").replace("å", "a")).strip("-")
    return f"{slug}-{int(edition)}"


def path(key: str) -> Path:
    return Path(settings.books_dir) / f"{key}.pdf"


def _rows(conn, sql: str, params: dict | tuple = ()) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(sql, params).fetchall()


# --- the scans ----------------------------------------------------------------------------------------------------

_lock = threading.Lock()


@lru_cache(maxsize=8)
def _reader(file: str, size: int):
    """The PDF, read as far as is needed and no further: one reader for each file (and size, so that a file put
    in place anew is read anew). Used under `_lock`: a reader is not to be asked from two threads at once."""
    from pypdf import PdfReader

    return PdfReader(file)


def read(pdf: Path) -> tuple[int, list[str]]:
    """How many pages a PDF has, and the label of each: the number printed on it, where the PDF says one."""
    from pypdf import PdfReader

    found = PdfReader(str(pdf))
    count = len(found.pages)
    try:
        labels = list(found.page_labels)
    except Exception:           # noqa: BLE001 - a PDF whose labels cannot be read is numbered 1, 2, 3
        labels = []
    if len(labels) != count:
        labels = [str(n) for n in range(1, count + 1)]
    return count, labels


def scan(key: str, seq: int) -> tuple[bytes, str]:
    """The picture of a page as it was scanned, and what kind of picture it is. A page that is not one picture
    (a PDF made otherwise) is the largest picture on it, as JPEG."""
    file = filestore.local(path(key))
    if file is None:
        raise NotFound(tx("the scan of this book is not here"))
    with _lock:
        reader = _reader(str(file), file.stat().st_size)
        if not 1 <= seq <= len(reader.pages):
            raise NotFound(tx("the book has no such page"))
        pictures = list(reader.pages[seq - 1].images)
        if not pictures:
            raise NotFound(tx("the page has no picture"))
        best = max(pictures, key=lambda p: len(p.data))
        data, name = best.data, best.name.lower()
    if name.endswith((".jpg", ".jpeg")):
        return data, "image/jpeg"
    from PIL import Image

    out = io.BytesIO()
    Image.open(io.BytesIO(data)).convert("RGB").save(out, "JPEG", quality=85)
    return out.getvalue(), "image/jpeg"


# --- what is said of them -----------------------------------------------------------------------------------------

def add(conn, pdf: Path, series: str, edition: int, *, texts: list[str] | None = None, whence: str | None = None,
        claims: str | None = None, key: str | None = None) -> dict:
    """Add a book: the scan put in its place on this disk (and in the bucket, where there is one), its pages with
    their labels, and the text of each where it has been read (`texts`, a page's text for each page, in order).
    Its key is made from its series and edition unless one is given (a long title, a short key). Added again, the
    pages' texts are put in anew."""
    pdf = Path(pdf)
    if not pdf.is_file():
        raise NotFound(tx("no such file"))
    count, labels = read(pdf)
    if texts is not None and len(texts) != count:
        raise Invalid(tx("the book has {0} pages and {1} texts were given", count, len(texts)))
    key = key or key_of(series, edition)
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", key):
        raise Invalid(tx("a book's key is small letters and numbers with dashes between"))
    there = path(key)
    if there.resolve() != pdf.resolve():
        there.parent.mkdir(parents=True, exist_ok=True)
        part = there.with_name(f".{there.name}.part")
        shutil.copyfile(pdf, part)
        part.replace(there)
    digest = hashlib.sha256()
    with open(there, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    conn.execute("""INSERT INTO ops.book (key, series, edition, claims, sha256, bytes, pages, whence)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (key) DO UPDATE SET sha256 = excluded.sha256, bytes = excluded.bytes,
                        pages = excluded.pages, whence = coalesce(excluded.whence, ops.book.whence),
                        claims = coalesce(excluded.claims, ops.book.claims)""",
                 (key, series.strip(), int(edition), claims, digest.hexdigest(), there.stat().st_size, count, whence))
    conn.execute("DELETE FROM ops.book_page WHERE book = %s", (key,))
    with conn.cursor() as cur:
        cur.executemany("INSERT INTO ops.book_page (book, seq, label, text) VALUES (%s, %s, %s, %s)",
                        [(key, n + 1, labels[n], (texts[n] if texts else "") or "") for n in range(count)])
    if filestore.bucket() is not None and filestore.held(filestore.name(there)) != there.stat().st_size:
        filestore.store(there)
    return {"key": key, "pages": count, "read": sum(1 for t in texts or [] if (t or "").strip())}


def files(conn) -> list[Path]:
    """The scan of every book: what a check of the store looks for."""
    return [path(k) for (k,) in conn.execute("SELECT key FROM ops.book ORDER BY key")]


def listing(conn) -> list[dict]:
    """The books there are, the earliest edition first."""
    return _rows(conn, """SELECT key, series, edition, claims, pages, whence,
                                 (SELECT count(*) FROM ops.book_page p WHERE p.book = b.key AND p.text <> '') AS pages_read
                          FROM ops.book b ORDER BY edition, series""")


def book(conn, key: str | None = None, *, claims: str | None = None, edition: int | None = None) -> dict:
    """A book by its key; or by the source key of what it says of the routes and its edition (the latest where
    none is said)."""
    if key:
        found = _rows(conn, "SELECT key, series, edition, claims, pages, whence FROM ops.book WHERE key = %s", (key,))
    else:
        found = _rows(conn, """SELECT key, series, edition, claims, pages, whence FROM ops.book
                               WHERE (%(c)s::text IS NULL OR claims = %(c)s) AND (%(e)s::int IS NULL OR edition = %(e)s)
                               ORDER BY edition DESC LIMIT 1""", {"c": claims, "e": edition})
    if not found:
        raise NotFound(tx("no such book"))
    return found[0]


def page(conn, key: str, label: str | None = None, seq: int | None = None) -> dict:
    """A page of a book, by the number printed on it or by where it is in the scan: its text as read, and the
    pages before and after it."""
    b = book(conn, key)
    if seq is None:
        found = conn.execute("SELECT min(seq) FROM ops.book_page WHERE book = %s AND label = %s",
                             (key, str(label or "").strip())).fetchone()[0]
        if found is None:
            raise NotFound(tx("the book has no page {0}", label))
        seq = found
    rows = {r["seq"]: r for r in _rows(conn, """SELECT seq, label, text FROM ops.book_page
                                                 WHERE book = %s AND seq BETWEEN %s AND %s""", (key, seq - 1, seq + 1))}
    if seq not in rows:
        raise NotFound(tx("the book has no such page"))
    return {**b, "seq": seq, "label": rows[seq]["label"], "text": rows[seq]["text"],
            "before": rows[seq - 1]["label"] if seq - 1 in rows else None, "before_seq": seq - 1 if seq - 1 in rows else None,
            "after": rows[seq + 1]["label"] if seq + 1 in rows else None, "after_seq": seq + 1 if seq + 1 in rows else None}


def search(conn, words: str, key: str | None = None, limit: int = HITS) -> list[dict]:
    """The pages whose text has the words (stemmed as Norwegian: «hytta» finds «hytter»), the best first, with the
    words shown where they stand on the page."""
    words = (words or "").strip()
    if not words:
        raise Invalid(tx("say what to look for"))
    return _rows(conn, """
        WITH q AS (SELECT websearch_to_tsquery('norwegian', %(w)s) AS q)
        SELECT p.book, b.series, b.edition, p.seq, p.label,
               ts_headline('norwegian', p.text, q.q, %(opts)s) AS said
        FROM ops.book_page p JOIN ops.book b ON b.key = p.book, q
        WHERE p.words @@ q.q AND (%(k)s::text IS NULL OR p.book = %(k)s)
        ORDER BY ts_rank(p.words, q.q) DESC, b.edition DESC, p.seq
        LIMIT %(n)s""", {"w": words, "k": key, "n": max(1, min(int(limit), 100)),
                         "opts": "MaxWords=60, MinWords=25, MaxFragments=2, FragmentDelimiter=' … ', StartSel=«, StopSel=»"})
