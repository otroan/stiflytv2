# The guidebooks

«Til fots i Norge» described DNT's marked routes, edition by edition. The
scans of the editions are kept in Stiflyt for those given the feature `books`
([ADR-011](../architecture/ADR-011-the-guidebooks.md)). The 2005 edition
numbers the routes as we do and is the authority on route numbers: it may be
used for the routes. The older editions number them otherwise and are
history: read and searched, never used to lay out or change a route.

There are six: the first edition, «Til fots. Reisebok over Norge» (1924),
«Til fots i fjellet» 1986, 1990 and 1993 (the guide under its earlier
title), and «Til fots i Norge» 2000 and 2005, all from the National
Library's scans. The 1924 scan shows the back of each page through the paper,
and its text is read less well. They count as one book where a route's text is looked up
(`claims` is `til_fots_i_norge` for each).

## In the pages

- On the front page, a route's text from a book is folded under its
  description, one fold for each edition, the earliest first. With the
  feature, each has a link to the page itself.
- `/bok` shows a page as it was scanned, with the pages before and after it
  (the arrow keys turn them), the text read from it, and a search of every
  page of every book. `/bok?b=til-fots-i-norge-2005&s=124` is page 124 (the
  number printed on it); `?n=128` is the 128th page of the scan;
  `?k=til_fots_i_norge&e=2005&s=124` is the page of the edition a route's
  text came from. `/bok` alone lists the books.

## For an assistant

- `book_page`: a page by the number printed on it, of an edition (the latest
  if none is said), and `turn` to go on to the next page or back.
- `search_books`: the pages that have the words (stemmed as Norwegian, so
  «hytta» also finds «hytter»), the best first, with the words where they
  stand.

## Endpoints

All need the feature, and only look.

| Endpoint | What it gives |
|---|---|
| `GET /api/v1/books` | The books, the earliest edition first: pages, and pages read |
| `GET /api/v1/books/search?q=&book=` | Pages with the words, the best first |
| `GET /api/v1/books/find?claims=&edition=` | The book a route's text was read from |
| `GET /api/v1/books/{key}/pages/{label}` | A page by its printed number (`?seq=` by where it is in the scan): its text, and the pages before and after |
| `GET /api/v1/books/{key}/scans/{seq}.jpg` | The page as it was scanned |

## Adding an edition

By whoever runs the server, from Python (there are four or five editions in
all):

```python
from stiflyt2.ops import books
books.add(conn, "scan.pdf", "Til fots i Norge", 2000, texts=texts,
          claims="til_fots_i_norge", whence="nb.no/items/…")
```

`texts` is the text read from each page, in order (OCR, for instance
`ocrmypdf -l nor --output-type none --sidecar pages.txt scan.pdf -`, where
the pages are parted by form feeds). Added again, the texts are put in anew.
The scan is copied to `settings.books_dir` and to the bucket.
