"""Onward: where a route that ends at the border leads on to, and how far

A route of ours that crosses into Sweden or Finland ends where Turrutebasen
ends, at the border (fem9 at the border by Reva, on to Skedbrostugan). Its
signs are to say where it leads, and how far in all. On the route: the place
at its end where it goes on (`onward_from`), what it leads to there
(`onward_to`) and how far on from that place (`onward_m`). All three or none.
Two routes that end at one border place may lead on to different places
(fem24a to Vauldalen, fem24b to Fjällnäs), so it is the route's, not the
place's.
"""
from alembic import op

revision = "d0021"
down_revision = "d0020"


def upgrade() -> None:
    op.execute("""
        ALTER TABLE core.route
            ADD COLUMN onward_from uuid REFERENCES core.place (id),
            ADD COLUMN onward_to text,
            ADD COLUMN onward_m integer CONSTRAINT route_onward_m CHECK (onward_m >= 0),
            ADD CONSTRAINT route_onward_whole CHECK (
                (onward_from IS NULL) = (onward_to IS NULL) AND (onward_to IS NULL) = (onward_m IS NULL))""")


def downgrade() -> None:
    op.execute("""ALTER TABLE core.route DROP CONSTRAINT route_onward_whole,
                  DROP COLUMN onward_m, DROP COLUMN onward_to, DROP COLUMN onward_from""")
