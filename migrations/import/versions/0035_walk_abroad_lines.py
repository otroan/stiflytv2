"""walk: the network's ways abroad, cut at the border, as lines a route may be laid on

A way of OpenStreetMap that crosses the border runs on inside Norway, where
the lines a route is laid on are Kartverket's. `walk.abroad` holds what of
each way lies outside Norway's outline (`walk.border`): the whole way where
all of it does, the part outside where it crosses. Made with each build.
"""
from alembic import op

revision = "0035"
down_revision = "0034"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE walk.abroad (ref text NOT NULL, geom geometry(LineString, 25833) NOT NULL);
        CREATE INDEX abroad_geom ON walk.abroad USING gist (geom);
        GRANT SELECT ON walk.abroad TO stiflyt2_api""")


def downgrade() -> None:
    op.execute("DROP TABLE walk.abroad")
