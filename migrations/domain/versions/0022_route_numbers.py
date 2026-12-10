"""Route numbers: a number kept back for a route to come

The register of route numbers (`domain/numbers.py`) is worked out from what is
there: the numbers our routes have and have had, and those Turrutebasen has.
What it cannot see is a number somebody means to use: that is kept here,
saying why, until a route takes it (`route_id`) or it is let go
(`released_at`). A number kept back is never kept back twice; one let go may
be kept back again.
"""
from alembic import op

revision = "d0022"
down_revision = "d0021"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE core.route_number (
            id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            code         text NOT NULL CONSTRAINT route_number_form
                         CHECK (code ~ '^[a-z]{3}[1-9][0-9]*[a-z]?v?$'),
            area         text NOT NULL CHECK (area ~ '^[a-z]{3}$' AND left(code, 3) = area),
            why          text NOT NULL CHECK (why <> ''),
            reserved_by  text NOT NULL,
            reserved_at  timestamptz NOT NULL DEFAULT now(),
            route_id     uuid REFERENCES core.route (id),
            used_at      timestamptz,
            released_by  text,
            released_at  timestamptz,
            CONSTRAINT route_number_used CHECK ((route_id IS NULL) = (used_at IS NULL)),
            CONSTRAINT route_number_released CHECK ((released_by IS NULL) = (released_at IS NULL))
        )""")
    op.execute("""CREATE UNIQUE INDEX route_number_kept ON core.route_number (code)
                  WHERE route_id IS NULL AND released_at IS NULL""")
    op.execute("CREATE INDEX route_number_area ON core.route_number (area)")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON core.route_number TO stiflyt2_api")
    op.execute("""CREATE TRIGGER undo_log AFTER INSERT OR UPDATE OR DELETE ON core.route_number
                  FOR EACH ROW EXECUTE FUNCTION core.log_for_undo()""")


def downgrade() -> None:
    op.execute("DROP TABLE core.route_number")
