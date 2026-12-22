"""Store evidence-bound candidate results apart from officer decisions."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "d36f930ea17c"
down_revision = "b4f2e10284dd"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "remediation_assessments",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("inspection_id", UUID(as_uuid=True), sa.ForeignKey("inspections.id"), nullable=False),
        sa.Column("actor_id", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("snapshot", JSONB(), nullable=False),
    )
    op.create_index("ix_remediation_assessments_inspection_id", "remediation_assessments", ["inspection_id"])
    op.execute("""
        CREATE FUNCTION prevent_remediation_history_change() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Candidate assessment history is append-only';
        END;
        $$;
    """)
    op.execute("""
        CREATE TRIGGER remediation_history_append_only
        BEFORE UPDATE OR DELETE ON remediation_assessments
        FOR EACH ROW EXECUTE FUNCTION prevent_remediation_history_change()
    """)


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM remediation_assessments)")):
        raise RuntimeError("Archive remediation assessment history before downgrade")
    op.drop_table("remediation_assessments")
    op.execute("DROP FUNCTION IF EXISTS prevent_remediation_history_change()")
