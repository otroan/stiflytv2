"""What a script or an assistant changes is saved as it is made

An item of work is what a person has changed at the map since they last saved
(d0017). A script and an assistant had one each as well, and nobody ever saved
those: nobody presses Save for them. Their changesets are now closed from the
start, one for each request (`places.current_changeset`), and the ones that
stand open are closed here. What is in them stands as it did, and Undo takes
it back all the same.
"""
from alembic import op

revision = "d0020"
down_revision = "d0019"


def upgrade() -> None:
    op.execute("""UPDATE core.changeset SET state = 'closed', closed_at = now()
                  WHERE state = 'open' AND coalesce(through, '') <> 'viewer'""")


def downgrade() -> None:
    pass
