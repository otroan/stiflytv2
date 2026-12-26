"""Who is let in, changed from the admin page (M8): through functions that check the one asking, not grants on tables

Until now only the command line could change who is let in, as the database's owner; the service could read `access`
and change nothing in it but one's profile and when one was last here (decided 2026-12-26: the admin page changes it,
through functions of the owner's that check the feature, rather than grants on the tables).

Each function is the owner's (SECURITY DEFINER), may be called by the service, and does one thing: list a person or
change their name and role, take them off the list, give or deny them a feature or leave it to their role, limit them
to areas and associations. Each first asks whether the one asking (by the address they signed in with) has the
feature `admin`, by the same rules the service follows (how the feature stands, their role, what they are given or
denied by name); and none changes the one asking's own access, so that nobody shuts themselves out. Each change is
kept in `access.change_log`, with who made it.
"""
from alembic import op

revision = "0043"
down_revision = "0042"

UP = r"""
CREATE TABLE access.change_log (
    id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    at      timestamptz NOT NULL DEFAULT now(),
    by      text NOT NULL,
    email   text NOT NULL,
    what    text NOT NULL,
    said    jsonb NOT NULL DEFAULT '{}'
);
GRANT SELECT ON access.change_log TO stiflyt2_api;

-- Whether someone may change who is let in: the feature `admin`, as `access.resolved` works it out.
CREATE FUNCTION access.is_admin(asking text) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = access, pg_temp AS $$
    SELECT CASE coalesce((SELECT state FROM access.feature WHERE key = 'admin'), 'given')
        WHEN 'off' THEN false
        WHEN 'all' THEN EXISTS (SELECT 1 FROM access.person WHERE email = lower(asking))
        ELSE coalesce(
            (SELECT given FROM access.person_feature WHERE email = lower(asking) AND feature = 'admin'),
            (SELECT 'admin' = ANY(r.features) FROM access.person p JOIN access.role r ON r.name = p.role
             WHERE p.email = lower(asking)),
            false)
    END
$$;

CREATE FUNCTION access._may(asking text, email text) RETURNS void
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = access, pg_temp AS $$
BEGIN
    IF NOT access.is_admin(asking) THEN
        RAISE EXCEPTION 'only one with the feature admin may change who is let in' USING ERRCODE = '42501';
    END IF;
    IF lower(asking) = lower(email) THEN
        RAISE EXCEPTION 'not one''s own access: ask another with the feature admin' USING ERRCODE = '42501';
    END IF;
END $$;

CREATE FUNCTION access.admin_person(asking text, email text, name text, role text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = access, pg_temp AS $$
BEGIN
    PERFORM access._may(asking, email);
    INSERT INTO access.person (email, name, role, added_by) VALUES (lower(btrim(email)), btrim(name), role, asking)
    ON CONFLICT ON CONSTRAINT person_pkey DO UPDATE SET name = EXCLUDED.name, role = EXCLUDED.role;
    INSERT INTO access.change_log (by, email, what, said)
    VALUES (asking, lower(btrim(email)), 'person', jsonb_build_object('name', btrim(name), 'role', role));
END $$;

CREATE FUNCTION access.admin_remove(asking text, email text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = access, pg_temp AS $$
BEGIN
    PERFORM access._may(asking, email);
    DELETE FROM access.person WHERE person.email = lower(btrim(admin_remove.email));
    IF NOT FOUND THEN
        RAISE EXCEPTION '% is not listed', email USING ERRCODE = 'P0002';
    END IF;
    INSERT INTO access.change_log (by, email, what) VALUES (asking, lower(btrim(email)), 'removed');
END $$;

CREATE FUNCTION access.admin_grant(asking text, email text, feature text, given boolean) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = access, pg_temp AS $$
BEGIN
    PERFORM access._may(asking, email);
    IF NOT EXISTS (SELECT 1 FROM access.person p WHERE p.email = lower(btrim(admin_grant.email))) THEN
        RAISE EXCEPTION '% is not listed', email USING ERRCODE = 'P0002';
    END IF;
    IF given IS NULL THEN
        DELETE FROM access.person_feature pf WHERE pf.email = lower(btrim(admin_grant.email)) AND pf.feature = admin_grant.feature;
    ELSE
        INSERT INTO access.person_feature (email, feature, given, by) VALUES (lower(btrim(email)), feature, given, asking)
        ON CONFLICT ON CONSTRAINT person_feature_pkey DO UPDATE SET given = EXCLUDED.given, by = EXCLUDED.by, at = now();
    END IF;
    INSERT INTO access.change_log (by, email, what, said)
    VALUES (asking, lower(btrim(email)), 'feature', jsonb_build_object('feature', feature, 'given', given));
END $$;

CREATE FUNCTION access.admin_limit(asking text, email text, areas text[], maintainers text[]) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = access, pg_temp AS $$
BEGIN
    PERFORM access._may(asking, email);
    UPDATE access.person p SET may_areas = nullif(areas, '{}'), may_maintainers = nullif(maintainers, '{}')
    WHERE p.email = lower(btrim(admin_limit.email));
    IF NOT FOUND THEN
        RAISE EXCEPTION '% is not listed', email USING ERRCODE = 'P0002';
    END IF;
    INSERT INTO access.change_log (by, email, what, said)
    VALUES (asking, lower(btrim(email)), 'limit', jsonb_build_object('areas', areas, 'maintainers', maintainers));
END $$;

REVOKE ALL ON FUNCTION access.is_admin(text), access._may(text, text), access.admin_person(text, text, text, text),
    access.admin_remove(text, text), access.admin_grant(text, text, text, boolean),
    access.admin_limit(text, text, text[], text[]) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION access.is_admin(text), access.admin_person(text, text, text, text),
    access.admin_remove(text, text), access.admin_grant(text, text, text, boolean),
    access.admin_limit(text, text, text[], text[]) TO stiflyt2_api;
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute("""
        DROP FUNCTION access.admin_limit(text, text, text[], text[]);
        DROP FUNCTION access.admin_grant(text, text, text, boolean);
        DROP FUNCTION access.admin_remove(text, text);
        DROP FUNCTION access.admin_person(text, text, text, text);
        DROP FUNCTION access._may(text, text);
        DROP FUNCTION access.is_admin(text);
        DROP TABLE access.change_log""")
