"""The winter: when each winter route is staked and open, and the year's staking tracks (the feature `winter`)

Decided 2026-11-26 and 2026-12-22: the area contact keeps when each winter route is open, winter by winter, here in
the tool (UT.no is to read them from the trail base); and the GPX tracks the people who stake the routes hand in are
tied to the routes and the winter they are of.

`ops.winter_period`: one row per route and winter (the year its spring is in: the winter 2027 is staked in February
2027). When it was staked, from when and until when it is open, and a word on it. A route is kept by its id as it
was, and read through what stands for it now (ADR-004).

`ops.staking_track`: a track (ops.track) said to be where a route was staked one winter. One track may be the
staking of several routes; a route may have several tracks in a winter.

Both are undone as the rest of operations is (ops.undo_log). The feature is the editor role's; others are given it.
"""
from alembic import op

revision = "0042"
down_revision = "0041"

UP = """
CREATE TABLE ops.winter_period (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    route_id    uuid NOT NULL,
    winter      int NOT NULL CHECK (winter BETWEEN 2000 AND 2200),
    staked_on   date,
    opens       date,
    closes      date,
    note        text CHECK (note IS NULL OR btrim(note) <> ''),
    updated_at  timestamptz NOT NULL DEFAULT now(),
    updated_by  text NOT NULL,
    UNIQUE (route_id, winter),
    CHECK (closes IS NULL OR opens IS NULL OR closes >= opens),
    CHECK (staked_on IS NOT NULL OR opens IS NOT NULL OR closes IS NOT NULL OR note IS NOT NULL)
);
CREATE INDEX winter_period_winter ON ops.winter_period (winter);

CREATE TABLE ops.staking_track (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    track_id    uuid NOT NULL REFERENCES ops.track(id) ON DELETE CASCADE,
    route_id    uuid NOT NULL,
    winter      int NOT NULL CHECK (winter BETWEEN 2000 AND 2200),
    tied_at     timestamptz NOT NULL DEFAULT now(),
    tied_by     text NOT NULL,
    UNIQUE (track_id, route_id)
);
CREATE INDEX staking_track_route ON ops.staking_track (route_id, winter);

CREATE TRIGGER undo_log AFTER INSERT OR UPDATE OR DELETE ON ops.winter_period
    FOR EACH ROW EXECUTE FUNCTION ops.log_for_undo();
CREATE TRIGGER undo_log AFTER INSERT OR UPDATE OR DELETE ON ops.staking_track
    FOR EACH ROW EXECUTE FUNCTION ops.log_for_undo();

GRANT SELECT, INSERT, UPDATE, DELETE ON ops.winter_period, ops.staking_track TO stiflyt2_api;

UPDATE access.role SET features = array(SELECT DISTINCT unnest(features || '{winter}') ORDER BY 1)
WHERE name = 'editor' AND NOT 'winter' = ANY(features);
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute("""
        UPDATE access.role SET features = array_remove(features, 'winter');
        DELETE FROM access.person_feature WHERE feature = 'winter';
        DROP TABLE ops.staking_track;
        DROP TABLE ops.winter_period""")
