"""Bind assessments to evidence and order dossier mutations."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "82cb3a94df10"
down_revision = "71ac29efbe01"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("inspections", sa.Column("evidence_revision", sa.Integer(), server_default="0", nullable=False))
    op.add_column("inspections", sa.Column("dossier_generation", sa.Integer(), server_default="0", nullable=False))
    op.add_column("inspections", sa.Column("assessment_state", sa.String(16), server_default="PENDING", nullable=False))
    op.execute("""
        UPDATE inspections i SET evidence_revision = (SELECT count(*) FROM inspection_images im WHERE im.inspection_id=i.id),
            assessment_state = CASE
                WHEN EXISTS (SELECT 1 FROM inspection_assessments a JOIN declaration_revisions r ON r.id=a.revision_id
                             WHERE r.inspection_id=i.id AND NOT coalesce((a.result->>'legacy')::boolean,false)) THEN 'STALE'
                WHEN compliance_status IS NOT NULL THEN 'LEGACY' ELSE 'PENDING' END
    """)
    op.execute("UPDATE inspections SET compliance_status=NULL WHERE assessment_state IN ('STALE','LEGACY')")
    op.add_column("inspection_assessments", sa.Column("evidence_revision", sa.Integer()))
    op.drop_constraint("inspection_assessments_revision_id_key", "inspection_assessments", type_="unique")
    op.create_unique_constraint("uq_assessment_input", "inspection_assessments", ["revision_id", "evidence_revision"])
    op.add_column("officer_decisions", sa.Column("inspection_id", UUID()))
    op.add_column("officer_decisions", sa.Column("sequence", sa.Integer()))
    op.execute("""
        WITH ordered AS (
            SELECT d.id, r.inspection_id, row_number() OVER
              (PARTITION BY r.inspection_id ORDER BY d.created_at, d.id) AS seq
            FROM officer_decisions d JOIN inspection_assessments a ON a.id=d.assessment_id
            JOIN declaration_revisions r ON r.id=a.revision_id
        )
        UPDATE officer_decisions d SET inspection_id=o.inspection_id, sequence=o.seq
        FROM ordered o WHERE d.id=o.id
    """)
    op.alter_column("officer_decisions", "inspection_id", nullable=False)
    op.alter_column("officer_decisions", "sequence", nullable=False)
    op.create_foreign_key("fk_decision_inspection", "officer_decisions", "inspections", ["inspection_id"], ["id"])
    op.create_unique_constraint("uq_decision_sequence", "officer_decisions", ["inspection_id", "sequence"])
    op.add_column("audit_logs", sa.Column("mutation_order", sa.BigInteger(), sa.Identity(), nullable=False))
    op.execute("""
        WITH ordered AS (SELECT id, row_number() OVER (ORDER BY timestamp,id) AS seq FROM audit_logs)
        UPDATE audit_logs a SET mutation_order=o.seq FROM ordered o WHERE a.id=o.id
    """)
    op.execute("""
        SELECT setval(pg_get_serial_sequence('audit_logs','mutation_order'),
                      coalesce((SELECT max(mutation_order) FROM audit_logs),0)+1,false)
    """)
    op.create_table(
        "extraction_attempts",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column("inspection_id", UUID(), sa.ForeignKey("inspections.id"), nullable=False),
        sa.Column("actor_id", UUID(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("evidence_revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("details", JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_extraction_attempts_inspection_id", "extraction_attempts", ["inspection_id"])


def downgrade():
    if op.get_bind().scalar(sa.text("""
        SELECT EXISTS (SELECT 1 FROM extraction_attempts
            UNION ALL SELECT 1 FROM inspection_assessments WHERE evidence_revision IS NOT NULL)
    """)):
        raise RuntimeError("Archive evidence-bound assessments and extraction attempts before downgrade")
    op.execute("""
        UPDATE inspections i SET compliance_status = (
            SELECT a.result->>'status' FROM inspection_assessments a
            JOIN declaration_revisions r ON r.id=a.revision_id WHERE r.inspection_id=i.id
              AND r.number=(SELECT max(rr.number) FROM declaration_revisions rr WHERE rr.inspection_id=i.id))
        WHERE i.assessment_state IN ('STALE','LEGACY')
    """)
    op.drop_table("extraction_attempts")
    op.drop_column("audit_logs", "mutation_order")
    op.drop_constraint("uq_decision_sequence", "officer_decisions")
    op.drop_constraint("fk_decision_inspection", "officer_decisions")
    op.drop_column("officer_decisions", "sequence")
    op.drop_column("officer_decisions", "inspection_id")
    op.drop_constraint("uq_assessment_input", "inspection_assessments")
    op.create_unique_constraint("inspection_assessments_revision_id_key", "inspection_assessments", ["revision_id"])
    op.drop_column("inspection_assessments", "evidence_revision")
    for name in ("assessment_state", "dossier_generation", "evidence_revision"):
        op.drop_column("inspections", name)
