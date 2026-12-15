"""The guidebooks the routes were described in, page by page: the feature `books`

«Til fots i Norge» came in editions, each describing the marked routes as they
were then. A book is a scan of one edition, kept as a file (`settings.books_dir`,
the bucket as its copy off the server); here is what is said of it and of each
of its pages:

- `ops.book`: the book, by a key of its own (til-fots-i-norge-2005), with its
  series and edition, where the scan came from, and under which source key what
  it says of a route is kept beside the route (core.source_reference).
- `ops.book_page`: each page of the scan, in order, with the number printed on
  it (the PDF's page label) and its text as read from the scan (OCR), searched
  with PostgreSQL's Norwegian stemming.

Books are few, and added by hand. Nothing here is changed from the pages.
"""
from alembic import op

revision = "0037"
down_revision = "0036"

UP = r"""
CREATE TABLE ops.book (
    key         text PRIMARY KEY CHECK (key ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
    series      text NOT NULL CHECK (btrim(series) <> ''),
    edition     integer NOT NULL CHECK (edition BETWEEN 1850 AND 2200),
    claims      text,                                  -- the source key of what it says of a route (til_fots_i_norge)
    sha256      text NOT NULL UNIQUE,
    bytes       bigint NOT NULL,
    pages       integer NOT NULL CHECK (pages > 0),
    whence      text,                                  -- where the scan came from
    added_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (series, edition)
);

CREATE TABLE ops.book_page (
    book        text NOT NULL REFERENCES ops.book (key) ON DELETE CASCADE,
    seq         integer NOT NULL CHECK (seq > 0),      -- the page in the scan, from 1
    label       text NOT NULL,                         -- the number printed on it, or what stands for one ([3], Omslag)
    text        text NOT NULL DEFAULT '',              -- read from the scan: a word may be misread
    words       tsvector GENERATED ALWAYS AS (to_tsvector('norwegian', text)) STORED,
    PRIMARY KEY (book, seq)
);
CREATE INDEX book_page_label ON ops.book_page (book, label);
CREATE INDEX book_page_words ON ops.book_page USING gin (words);

GRANT SELECT, INSERT, UPDATE, DELETE ON ops.book, ops.book_page TO stiflyt2_api;
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute("DROP TABLE ops.book_page; DROP TABLE ops.book")
