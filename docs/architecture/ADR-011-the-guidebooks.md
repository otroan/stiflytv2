# ADR-011: The guidebooks the routes were described in

Status: built 2026-12-15 (`src/stiflyt2/ops/books.py`, `api/books.py`; import
migration `0037`). The feature `books`.

## The problem

«Til fots i Norge», DNT's guide to the marked routes, came in editions. Each
describes the routes as they were then: their numbers, names, times, where
they went and whether they were marked. The 2005 edition was read in on
2026-12-14: what it says of a route is kept beside the route, never in its
description (`routes.from_the_book`), and the routes it has that Turrutebasen
lacks were laid out as sketches from it. That text was cut to a heading and a
paragraph, read from a scan with the misreadings that come with that, and the
page it came from could not be seen.

With four or five editions, a route has a history: when it came, what it was
called, when it was laid another way, when it went. An assistant asked when a
route was given up, or where it once went, can find out only if it can read
the books.

## Decision

1. **A book is a scan of one edition**, as a PDF the National Library of
   Norway gives (a picture of each page, and the number printed on it as the
   page's label). It is kept once on the server's disk (`settings.books_dir`)
   under a key of its own (`til-fots-i-norge-2005`), and the bucket has its
   copy off the server, as for tracks. A page is shown as the picture it was
   scanned as, taken from the PDF as it is asked for (`pypdf`).
2. **What is said of a book is in `ops.book`, and of each page in
   `ops.book_page`**: its label and its text as read from the picture (OCR),
   searched with PostgreSQL's Norwegian stemming. A book names the source key
   under which what it says of the routes is kept beside them
   (`til_fots_i_norge`), so that a route's text finds its page.
3. **A route keeps what each edition says of it**, the earliest first
   (`routes.in_the_books`); `in_the_book` is the latest. Kept again from an
   edition, that edition's text is replaced and the others stay.
4. **Books are added by hand**, by whoever runs the server, with
   `books.add` (the scan, its series and edition, and the texts read from its
   pages). There are four or five editions in all; the pages offer no way to
   add one.
5. **The 2005 edition helps with the routes; the older ones are history**
   (decided 2026-12-15). The 2005 edition numbers the routes as we do and is
   the authority on route numbers: what it says may be used for a route
   (its number, its name, where it goes), as was done when it was read in,
   with the route responsible's word for each change. The older editions
   number the routes otherwise: they are read and searched, and no route is
   laid out, moved, renamed or numbered from them.
6. **Only those given the feature see them**: the page `/bok`, the link from
   a route's text to its page, the endpoints under `/api/v1/books`, and the
   assistant's `book_page` and `search_books`. The scans are DNT's own books,
   fetched from the National Library: whether DNT may share them further, and
   with whom, is DNT's to settle, and until then they are for those it gives
   the feature to.

## What follows

- A route's history can be read edition by edition on the front page (one
  fold for each) and by an assistant, which can also go on to the next page,
  where a route's text often continues.
- The texts are read with OCR: a word may be misread, and the books describe
  the routes as they were. Neither is the route's description, nor is either
  sent to Kartverket or UT.no.
- Reading an edition's routes into texts beside the routes (number, heading,
  time, text, matched by number and names) is done for each edition by hand,
  as it was for 2005; the pages and their search need nothing of that.
