"""What a route or a stretch comes from is taken back with the change that said it

`core.source_reference` says what a route was made from (a candidate of
Turrutebasen's) and what a stretch was adopted from. It was not logged for undo:
taking back a route made from a candidate, a candidate added as a piece, or a
route said afterwards to be made from a candidate (`routes.made_from`) left the
reference behind, and the candidate counted as made. Logged as the other tables
are, by its id, it is taken back and brought back with the rest; the service is
let delete a reference for that (it never does otherwise).
"""
from alembic import op

revision = "d0023"
down_revision = "d0022"


def upgrade() -> None:
    op.execute("""CREATE TRIGGER undo_log AFTER INSERT OR UPDATE OR DELETE ON core.source_reference
                  FOR EACH ROW EXECUTE FUNCTION core.log_for_undo()""")
    op.execute("GRANT DELETE ON core.source_reference TO stiflyt2_api")


def downgrade() -> None:
    op.execute("REVOKE DELETE ON core.source_reference FROM stiflyt2_api")
    op.execute("DROP TRIGGER undo_log ON core.source_reference")
