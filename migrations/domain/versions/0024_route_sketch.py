"""A route may be a sketch: laid out roughly, by a script, and not yet looked at

Routes laid out automatically from a guide (Til fots i Norge) are rough and
tentative. `sketch` says so and why. A sketch is in none of the default
views: the lists of an area, the map, the field page. One may show them,
greyed, and change them as any route; made a route proper ("promoted"), the
mark goes.
"""
from alembic import op

revision = "d0024"
down_revision = "d0023"


def upgrade() -> None:
    op.execute("ALTER TABLE core.route ADD COLUMN sketch text CHECK (sketch IS NULL OR btrim(sketch) <> '')")


def downgrade() -> None:
    op.execute("ALTER TABLE core.route DROP COLUMN sketch")
