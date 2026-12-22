"""Bind assessments and dossier locking to the active ruleset."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "b4f2e10284dd"
down_revision = "94ec2c35b4b0"
branch_labels = None
depends_on = None

INITIAL_VERSION = "PCR evidence review 2026-11-27 v2"


def upgrade():
    table = op.create_table(
        "legal_ruleset",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("version", sa.String(120), nullable=False),
        sa.Column("activated_versions", JSONB(), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_legal_ruleset_singleton"),
    )
    op.bulk_insert(table, [{"id": 1, "version": INITIAL_VERSION, "activated_versions": [INITIAL_VERSION]}])
    op.add_column("inspection_assessments", sa.Column("legal_version", sa.String(120)))
    op.execute("UPDATE inspection_assessments SET legal_version = NULLIF(result->>'legal_version', '')")
    op.drop_constraint("uq_assessment_input", "inspection_assessments", type_="unique")
    op.create_unique_constraint("uq_assessment_versioned_input", "inspection_assessments",
                                ["revision_id", "evidence_revision", "legal_version"])
    op.execute("UPDATE inspections SET assessment_state='STALE', compliance_status=NULL WHERE assessment_state='CURRENT'")
    op.create_index("ix_audit_logs_inspection_order", "audit_logs", ["inspection_id", "mutation_order"])


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT jsonb_array_length(activated_versions) > 1 FROM legal_ruleset WHERE id = 1")):
        raise RuntimeError("Archive ruleset activation history before downgrade")
    if op.get_bind().scalar(sa.text("""
        SELECT EXISTS (SELECT 1 FROM inspection_assessments
                       GROUP BY revision_id, evidence_revision
                       HAVING evidence_revision IS NOT NULL AND count(*) > 1)
    """)):
        raise RuntimeError("Archive multiple ruleset assessments before downgrade")
    op.drop_constraint("uq_assessment_versioned_input", "inspection_assessments", type_="unique")
    op.drop_index("ix_audit_logs_inspection_order", table_name="audit_logs")
    op.create_unique_constraint("uq_assessment_input", "inspection_assessments", ["revision_id", "evidence_revision"])
    op.drop_column("inspection_assessments", "legal_version")
    op.drop_table("legal_ruleset")
