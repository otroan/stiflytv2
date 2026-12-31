"""Who to ask in an association (the feature `contacts`)

An association maintains routes, and its page on dnt.no is an office's or a board's. Who sees to the marking, there or
in one area, is known by those who work with it, and is written down here.

These are details about people. The table is not in the undo log, which would keep what is taken out, and what happens
to it is told without what it said (`stiflyt2/ops/contacts.py`): what is deleted is gone, but for the backups of the
days before.

The feature is the editor role's, and the area contacts'.
"""
from alembic import op

revision = "0053"
down_revision = "0052"

UP = """
CREATE TABLE ops.association_contact (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    association  text NOT NULL,
    area         text CHECK (area ~ '^[a-z]{3}$'),
    name         text NOT NULL CHECK (btrim(name) <> ''),
    email        text,
    phone        text,
    note         text,
    said_at      timestamptz NOT NULL DEFAULT now(),
    said_by      text NOT NULL
);
CREATE INDEX ON ops.association_contact (association);
GRANT SELECT, INSERT, UPDATE, DELETE ON ops.association_contact TO stiflyt2_api;

UPDATE access.role SET features = array(SELECT DISTINCT unnest(features || '{contacts}') ORDER BY 1)
WHERE name IN ('editor', 'omradekontakt') AND NOT 'contacts' = ANY(features);
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute("""
        UPDATE access.role SET features = array_remove(features, 'contacts');
        DELETE FROM access.person_feature WHERE feature = 'contacts';
        DROP TABLE ops.association_contact""")
