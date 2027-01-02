"""Routes in the order of their numbers

Lists of routes were ordered by how long the code is and then by the code, so that jot9 comes before jot10. It also put
ron35a after ron36, and a winter route among the next hundred. Said once, here, and the same in `numbers.order`: the
letters, the number as a number, and what comes after it; jot3 before jot03, which is a number misspelt.
"""
from alembic import op

revision = "d0030"
down_revision = "d0029"


def upgrade() -> None:
    op.execute("""
        CREATE FUNCTION core.by_number(code text) RETURNS text LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
            SELECT lower(substring(code FROM '^[^0-9]*')) || lpad(coalesce(substring(code FROM '^[^0-9]*([0-9]{1,9})'), ''), 9, '0')
                   || lower(coalesce(substring(code FROM '^[^0-9]*[0-9]*(.*)$'), ''))
                   || chr(1) || lpad(length(code)::text, 3, '0') COLLATE "C" $$""")
    op.execute("GRANT EXECUTE ON FUNCTION core.by_number(text) TO stiflyt2_api")


def downgrade() -> None:
    op.execute("DROP FUNCTION core.by_number(text)")
