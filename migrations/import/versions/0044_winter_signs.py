"""Signs of the winter: what is decided about a site, a post or a sign is of a season

The winter routes have signs on posts of their own (ADR-006; decided 2026-11-26 and 2026-12-27). A hut and its
junctions are shared by the seasons, so what is kept about a site or a post there has to say which season's it is:
the winter's post moved must not move the summer's. An order is of one season's signs.

What was decided before is the summer's. The rows as they were in `ops.undo_log` say so too, so that a decision made
before this can still be taken back.
"""
from alembic import op

revision = "0044"
down_revision = "0043"

UP = """
ALTER TABLE ops.sign_site  ADD COLUMN season text NOT NULL DEFAULT 'summer' CHECK (season IN ('summer', 'winter'));
ALTER TABLE ops.sign_post  ADD COLUMN season text NOT NULL DEFAULT 'summer' CHECK (season IN ('summer', 'winter'));
ALTER TABLE ops.sign       ADD COLUMN season text NOT NULL DEFAULT 'summer' CHECK (season IN ('summer', 'winter'));
ALTER TABLE ops.sign_order ADD COLUMN season text NOT NULL DEFAULT 'summer' CHECK (season IN ('summer', 'winter'));

ALTER TABLE ops.sign_site DROP CONSTRAINT sign_site_at_type_at_id_key;
ALTER TABLE ops.sign_site ADD CONSTRAINT sign_site_at UNIQUE (season, at_type, at_id);
ALTER TABLE ops.sign_post DROP CONSTRAINT sign_post_node_id_no_key;
ALTER TABLE ops.sign_post ADD CONSTRAINT sign_post_at UNIQUE (season, node_id, no);
ALTER TABLE ops.sign DROP CONSTRAINT sign_found_by;
ALTER TABLE ops.sign ADD CONSTRAINT sign_found_by UNIQUE (season, node_id, first_edge, to_type, to_id, route);

UPDATE ops.undo_log SET old = old || '{"season": "summer"}'
WHERE tbl IN ('sign_site', 'sign_post', 'sign') AND old IS NOT NULL;
"""

DOWN = """
SELECT set_config('stiflyt2.undoing', 'on', true);
DELETE FROM ops.sign WHERE season = 'winter';
DELETE FROM ops.sign_post WHERE season = 'winter';
DELETE FROM ops.sign_site WHERE season = 'winter';
DELETE FROM ops.sign_order WHERE season = 'winter';
SELECT set_config('stiflyt2.undoing', 'off', true);

ALTER TABLE ops.sign_site DROP CONSTRAINT sign_site_at;
ALTER TABLE ops.sign_site ADD CONSTRAINT sign_site_at_type_at_id_key UNIQUE (at_type, at_id);
ALTER TABLE ops.sign_post DROP CONSTRAINT sign_post_at;
ALTER TABLE ops.sign_post ADD CONSTRAINT sign_post_node_id_no_key UNIQUE (node_id, no);
ALTER TABLE ops.sign DROP CONSTRAINT sign_found_by;
ALTER TABLE ops.sign ADD CONSTRAINT sign_found_by UNIQUE (node_id, first_edge, to_type, to_id, route);

ALTER TABLE ops.sign_site  DROP COLUMN season;
ALTER TABLE ops.sign_post  DROP COLUMN season;
ALTER TABLE ops.sign       DROP COLUMN season;
ALTER TABLE ops.sign_order DROP COLUMN season;
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute(DOWN)
