"""A sign's arrow points left or right

A sign has its arrow at one of its two ends. There is no sign that points
straight ahead, though one could be said and was worked out for a way that
left nearly straight on past the post. What was said so by hand goes back to
what is worked out, and the table takes the two that there are.
"""
from alembic import op

revision = "0032"
down_revision = "0031"


def upgrade() -> None:
    # No change of anybody's: nothing for an undo to take back.
    op.execute("SELECT set_config('stiflyt2.undoing', 'on', true)")
    op.execute("UPDATE ops.sign SET direction = NULL WHERE direction = 'rett fram'")
    op.execute("SELECT set_config('stiflyt2.undoing', 'off', true)")
    op.execute("ALTER TABLE ops.sign DROP CONSTRAINT sign_direction_check")
    op.execute("ALTER TABLE ops.sign ADD CONSTRAINT sign_direction_check CHECK (direction IN ('venstre', 'høyre'))")


def downgrade() -> None:
    op.execute("ALTER TABLE ops.sign DROP CONSTRAINT sign_direction_check")
    op.execute("""ALTER TABLE ops.sign ADD CONSTRAINT sign_direction_check
                  CHECK (direction IN ('venstre', 'rett fram', 'høyre'))""")
