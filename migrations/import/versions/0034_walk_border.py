"""walk: Norway's border, and which of the network's stretches lie abroad

The planner's network goes 40 km into Sweden and Finland. Routes of ours
that lead on over the border may be laid there on OpenStreetMap's ways (Ole,
2026-12-09: "Lisens er akseptabel inntil videre"), never inside Norway, where
the lines are Kartverket's. What lies abroad is told by Norway's outline: the
counties of Kartverket's administrative units, put together and cut in pieces
for quick looking up (`walk.border`), fetched with each build. A stretch of
the network whose middle lies outside it is `abroad`.
"""
from alembic import op

revision = "0034"
down_revision = "0033"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE walk.border (geom geometry(Polygon, 25833) NOT NULL);
        CREATE INDEX border_geom ON walk.border USING gist (geom);
        ALTER TABLE walk.edge ADD COLUMN abroad boolean NOT NULL DEFAULT false;
        GRANT SELECT ON walk.border TO stiflyt2_api""")


def downgrade() -> None:
    op.execute("ALTER TABLE walk.edge DROP COLUMN abroad; DROP TABLE walk.border")
