"""What a book says of a route names the book it was read from

A route's texts from «Til fots i Norge» were kept by edition alone, when there
was one edition (2005). With the books before it, guides to single areas among
them, two books may share a year: each text now says its book (its key in
`ops.book`, til-fots-i-norge-2005) and series. The texts kept so far are the
2005 edition's.
"""
from alembic import op

revision = "d0025"
down_revision = "d0024"


def upgrade() -> None:
    op.execute("""UPDATE core.source_reference
                  SET detail = detail || jsonb_build_object('book', 'til-fots-i-norge-' || (detail->>'edition'),
                                                            'series', 'Til fots i Norge'),
                      external_id = 'til-fots-i-norge-' || (detail->>'edition') || ':' || (detail->>'no')
                  WHERE source_key = 'til_fots_i_norge' AND ref_type = 'claim' AND NOT detail ? 'book'""")


def downgrade() -> None:
    op.execute("""UPDATE core.source_reference SET detail = detail - 'book' - 'series',
                         external_id = (detail->>'edition') || ':' || (detail->>'no')
                  WHERE source_key = 'til_fots_i_norge' AND ref_type = 'claim'""")
