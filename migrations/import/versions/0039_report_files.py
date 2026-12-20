"""A report's own files: the report as it was written (PDF, Word, a spreadsheet)

Decided 2026-11-23 that the report as a document is kept elsewhere (SharePoint) and a report here links to it. Asked
2026-12-20 that an inspection or a work party may also be given as a file, uploaded with it: kept as photos are, once
by the digest of what is in it, on the disk and in the bucket (`settings.documents_dir`, `documents/` there), with the
name it came with. A file taken off a report is marked so, and can be taken back as any change to a report can.
"""
from alembic import op

revision = "0039"
down_revision = "0038"

UP = r"""
CREATE TABLE ops.report_file (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    report_id   uuid NOT NULL,
    sha256      text NOT NULL,                     -- of the file: where it is kept (the same file on two reports, once)
    ext         text NOT NULL CHECK (ext IN ('pdf', 'docx', 'doc', 'xlsx', 'xls', 'odt', 'ods', 'pptx', 'rtf', 'txt')),
    bytes       bigint NOT NULL,
    name        text NOT NULL,                     -- as it came, to be saved under again
    made_at     timestamptz NOT NULL DEFAULT now(),
    made_by     text NOT NULL,
    removed_at  timestamptz,
    removed_by  text
);
CREATE INDEX report_file_report ON ops.report_file (report_id);

CREATE TRIGGER undo_log AFTER INSERT OR UPDATE OR DELETE ON ops.report_file
    FOR EACH ROW EXECUTE FUNCTION ops.log_for_undo();

GRANT SELECT, INSERT, UPDATE ON ops.report_file TO stiflyt2_api;
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute("DROP TABLE ops.report_file")
