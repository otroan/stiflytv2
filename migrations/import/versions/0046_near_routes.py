"""Trails without a route number: near routes, apart from those that are not ours (decided 2026-12-29)

A trail DNT looks after near where people live is DNT's though it has no number: a near route («nærrute»). It is said
to be that, or not to be ours; what was said to be local before this is not ours. One that is of no area (more than
15 km from the nearest numbered route) can be said of too.
"""
from alembic import op

revision = "0046"
down_revision = "0045"

UP = """
ALTER TABLE ops.local_trail ADD COLUMN kind text NOT NULL DEFAULT 'not_ours' CHECK (kind IN ('near', 'not_ours'));
ALTER TABLE ops.local_trail ALTER COLUMN area DROP NOT NULL;
UPDATE ops.undo_log SET old = old || '{"kind": "not_ours"}' WHERE tbl = 'local_trail' AND old IS NOT NULL;
"""
DOWN = """
SELECT set_config('stiflyt2.undoing', 'on', true);
DELETE FROM ops.local_trail WHERE area IS NULL OR kind = 'near';
SELECT set_config('stiflyt2.undoing', 'off', true);
ALTER TABLE ops.local_trail ALTER COLUMN area SET NOT NULL;
ALTER TABLE ops.local_trail DROP COLUMN kind;
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute(DOWN)
