"""The signs that hang near the towns, as DNT Oslo's sign database has them (the feature `networks`)

`ops.hung_sign`: a copy of an export, by the sign database's own numbers, overwritten by each reading and in no undo
log. Who changed a sign and what they noted of it are not kept. One that is no longer in the export is kept, with since
when.
"""
from alembic import op

revision = "0049"
down_revision = "0048"

UP = """
CREATE TABLE ops.hung_sign (
    number      text PRIMARY KEY,
    spot        text,
    area        text,
    status      text,
    arrow       text,
    put_up      date,
    checked     date,
    lines       jsonb NOT NULL DEFAULT '[]',
    geom        geometry(Point, 25833),
    read_at     timestamptz NOT NULL DEFAULT now(),
    gone_at     timestamptz
);
CREATE INDEX hung_sign_geom ON ops.hung_sign USING gist (geom);
GRANT SELECT, INSERT, UPDATE, DELETE ON ops.hung_sign TO stiflyt2_api;
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute("DROP TABLE ops.hung_sign")
