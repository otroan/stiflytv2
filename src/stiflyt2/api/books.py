"""The guidebooks over HTTP, and for an assistant: the feature `books`.

Everything here only looks: the books are added by hand (`ops.books.add`). The page `/bok` shows a page of a book
as it was scanned, with the pages before and after it and the text read from it.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI, Path, Query, Response
from psycopg_pool import ConnectionPool
from pydantic import Field

from stiflyt2.api import auth, mcp
from stiflyt2.ops import books

V1 = "/api/v1/books"
May = Annotated[str, Depends(auth.may("books"))]
Key = Annotated[str, Path(pattern="^[a-z0-9]+(-[a-z0-9]+)*$", max_length=80)]


def register(app: FastAPI, read: ConnectionPool, write: ConnectionPool) -> None:
    @app.get(V1)
    def listed(_: May) -> list[dict]:
        """The books there are, the earliest edition first: how many pages each has, and how many have been read."""
        with read.connection() as conn:
            return books.listing(conn)

    @app.get(f"{V1}/search")
    def searched(_: May, q: Annotated[str, Query(min_length=1, max_length=200)],
                 book: Annotated[str | None, Query(max_length=80)] = None,
                 limit: Annotated[int, Query(ge=1, le=100)] = books.HITS) -> list[dict]:
        """The pages whose text has the words (stemmed as Norwegian), the best first, with the words where they
        stand. Words in quotes are found together; a minus before a word, pages without it."""
        with read.connection() as conn:
            return books.search(conn, q, book, limit)

    @app.get(f"{V1}/find")
    def found(_: May, claims: Annotated[str, Query(max_length=80)], edition: int | None = None) -> dict:
        """The book that what is kept beside the routes under this source key (til_fots_i_norge) was read from, of
        the edition, or the latest."""
        with read.connection() as conn:
            return books.book(conn, claims=claims, edition=edition)

    @app.get(f"{V1}/{{key}}/pages/{{label}}")
    def one_page(key: Key, label: Annotated[str, Path(max_length=40)], _: May, seq: int | None = None) -> dict:
        """A page, by the number printed on it (or by where it is in the scan, `seq`): its text as read from the
        scan, and the pages before and after it."""
        with read.connection() as conn:
            return books.page(conn, key, label, seq)

    @app.get(f"{V1}/{{key}}/scans/{{seq}}.jpg")
    def picture(key: Key, seq: Annotated[int, Path(ge=1, le=5000)], _: May) -> Response:
        """The page as it was scanned."""
        data, kind = books.scan(key, seq)
        return Response(data, media_type=kind, headers={"Cache-Control": "private, max-age=31536000, immutable"})


class BookPage(mcp.Args):
    page: str = Field(max_length=40, description="The page: the number printed on it (124), as `in_the_book` gives it")
    book: str | None = Field(None, max_length=80, description="Which book, by its key as `search_books` gives it "
                                                              "(til-fots-i-norge-2005). Left out: by `edition`")
    edition: int | None = Field(None, ge=1850, le=2200, description="The edition of the guide, by its year. Left out: "
                                                                    "the latest")
    series: str = Field("til_fots_i_norge", max_length=80, description="Which book: the source key of what it says "
                                                                        "of the routes (til_fots_i_norge)")
    turn: int = Field(0, ge=-20, le=20, description="Pages on from that one (1, the next; -1, the one before)")


@mcp.tool("Read a page of a guidebook the routes were described in", feature="books")
def book_page(c: mcp.Call, a: BookPage) -> dict:
    """A page of «Til fots i Norge», as read from a scan of the book (OCR: a word may be misread), with the pages
    before and after it. `in_the_book` of a route says its edition and page; the text there is cut, and a route's
    text often goes on to the next page. What the book says is how it was then: the route may have changed since,
    and a person who knows it says what is right. The 2005 edition numbers the routes as we do and is the authority
    on route numbers; the older editions number them otherwise and are history: do not lay out, move, rename or
    number a route from them. `scan` is where a person signed in sees the page itself."""
    found = books.book(c.conn, a.book) if a.book else books.book(c.conn, claims=a.series, edition=a.edition)
    told = books.page(c.conn, found["key"], a.page)
    if a.turn:
        told = books.page(c.conn, found["key"], seq=told["seq"] + a.turn)
    return {**told, "scan": f"/bok?b={found['key']}&s={told['label']}"}


class SearchBooks(mcp.Args):
    words: str = Field(min_length=1, max_length=200, description="What to look for: a place, a hut, a route's "
                                                                  "heading. Stemmed as Norwegian; quotes keep words together")
    book: str | None = Field(None, max_length=80, description="Only this book, by its key")
    edition: int | None = Field(None, ge=1850, le=2200, description="Only this edition of the guide, by its year")
    series: str = Field("til_fots_i_norge", max_length=80, description="Which book, as for `book_page`")


@mcp.tool("Search the guidebooks the routes were described in", feature="books")
def search_books(c: mcp.Call, a: SearchBooks) -> dict:
    """The pages of «Til fots i Norge» and the books before it (every edition there is, the guides to single areas
    among them, or one book), whose text has the words, the best first, with the words where they stand (between «
    and »). Read a page whole with `book_page`, by the book's key. Editions differ: a
    route may have another number, another name or another way in each, or be in one and not the next. Only the
    2005 edition numbers the routes as we do; the older ones are history, to tell a person what was, and no route is
    changed from them."""
    key = a.book or (books.book(c.conn, claims=a.series, edition=a.edition)["key"] if a.edition else None)
    hits = books.search(c.conn, a.words, key)
    return {"pages": hits, "count": len(hits),
            "books": [{k: b[k] for k in ("key", "series", "edition")} for b in books.listing(c.conn)]}
