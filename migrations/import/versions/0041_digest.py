"""The morning e-mail: told what is new on the routes of one's areas (the feature `digest`)

A person who has it on is sent one e-mail in the morning, when there is something to tell: issues and notices
others have said on the routes of their areas since the e-mail before, and notices that end within a week. Each
switches it on for themselves (decided 2026-12-20), so the feature is for all who are let in; it is off for each
until they say otherwise.

`digest_since` on the profile is both: NULL is off; otherwise it is when what the next e-mail tells begins (when it
was switched on, or when the last one was made).
"""
from alembic import op

revision = "0041"
down_revision = "0040"


def upgrade() -> None:
    op.execute("ALTER TABLE access.profile ADD COLUMN digest_since timestamptz")
    op.execute("""INSERT INTO access.feature (key, state, by) VALUES ('digest', 'all', 'migration 0041')
                  ON CONFLICT (key) DO NOTHING""")


def downgrade() -> None:
    op.execute("DELETE FROM access.feature WHERE key = 'digest'")
    op.execute("ALTER TABLE access.profile DROP COLUMN digest_since")
