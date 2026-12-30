"""A sign post is verified: somebody has looked at where it stands, and the arrows are right from there

Where a post stands decides which way its arrows point. Nearly every post is only assumed to stand where it does, and held
against the signs that hang there half of such arrows were the wrong way (December 2026). Placed and verified are two
things: one may be put where somebody thinks it stands.
"""
from alembic import op

revision = "0052"
down_revision = "0051"


def upgrade() -> None:
    op.execute("""
        ALTER TABLE ops.sign_post ADD COLUMN verified_at timestamptz, ADD COLUMN verified_by text;
        ALTER TABLE ops.net_site ADD COLUMN verified_at timestamptz, ADD COLUMN verified_by text""")


def downgrade() -> None:
    op.execute("""
        ALTER TABLE ops.sign_post DROP COLUMN verified_at, DROP COLUMN verified_by;
        ALTER TABLE ops.net_site DROP COLUMN verified_at, DROP COLUMN verified_by""")
