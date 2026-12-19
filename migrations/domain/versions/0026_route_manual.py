"""A route may be on the manual list: for a person to look at, and what

What a script or an assistant could not settle about a route (the book says
another hut, a stretch is walked twice, an end stops short of the hut) was
kept in a list beside the tool. `manual` says it on the route itself: what a
person is to look at. The maps draw such routes apart, in a colour of their
own, until a person says the route is done or takes the mark away.
"""
from alembic import op

revision = "d0026"
down_revision = "d0025"


def upgrade() -> None:
    op.execute("ALTER TABLE core.route ADD COLUMN manual text CHECK (manual IS NULL OR btrim(manual) <> '')")


def downgrade() -> None:
    op.execute("ALTER TABLE core.route DROP COLUMN manual")
