"""A placed post remembers which way its signs point

An arrow is worked out from the routes each time, so a route that is mended
(a stretch laid on a path, a junction moved) can turn an arrow on a post a
person has placed with care, and nothing said so. With the post is now kept
which way each sign on it pointed when it was placed, by the junction and
the stretch the sign leaves by: a sign whose arrow comes out the other way
says that it has turned, until the post is moved or the arrows are said to
be right.
"""
from alembic import op

revision = "0033"
down_revision = "0032"


def upgrade() -> None:
    op.execute("ALTER TABLE ops.sign_post ADD COLUMN arrows jsonb")


def downgrade() -> None:
    op.execute("ALTER TABLE ops.sign_post DROP COLUMN arrows")
