"""Add revision-bound assessment and officer history. Existing dossiers retain ownership."""
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB
from alembic import op

revision = "71ac29efbe01"
down_revision = "1b35418670dd"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("declaration_revisions",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column("inspection_id", UUID(), sa.ForeignKey("inspections.id"), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("actor_id", UUID(), sa.ForeignKey("users.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("data", JSONB(), nullable=False),
        sa.UniqueConstraint("inspection_id", "number"))
    op.create_table("inspection_assessments",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column("revision_id", UUID(), sa.ForeignKey("declaration_revisions.id"), unique=True, nullable=False),
        sa.Column("actor_id", UUID(), sa.ForeignKey("users.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("result", JSONB(), nullable=False))
    op.create_table("officer_decisions",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column("assessment_id", UUID(), sa.ForeignKey("inspection_assessments.id"), nullable=False),
        sa.Column("officer_id", UUID(), sa.ForeignKey("officers.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("outcome", sa.String(20), nullable=False),
        sa.Column("reason", sa.String(64)), sa.Column("explanation", sa.String()))
    op.create_index("ix_officer_decisions_assessment_id", "officer_decisions", ["assessment_id"])
    # Existing data remains in its original tables. Capture the known system result
    # and evidence before the first subsequent extraction can replace the projection.
    op.execute("""INSERT INTO declaration_revisions (id, inspection_id, number, data)
        SELECT gen_random_uuid(), i.id, 1, jsonb_build_object('imported','UNKNOWN',
        'overrides','{}'::jsonb,'applicability','{}'::jsonb,'legacy',true,
        'unassessed_findings', CASE WHEN i.compliance_status IS NULL THEN jsonb_build_object(
          'violations',(SELECT jsonb_agg(to_jsonb(v)) FROM violations v WHERE v.inspection_id=i.id),
          'references',(SELECT jsonb_agg(to_jsonb(l)) FROM legal_references l WHERE l.inspection_id=i.id),
          'actions',(SELECT jsonb_agg(to_jsonb(c)) FROM corrective_actions c WHERE c.inspection_id=i.id))
          END,
        'ocr', jsonb_build_object('declarations',COALESCE((SELECT jsonb_agg(to_jsonb(d) ORDER BY d.created_at,d.id)
          FROM declarations d WHERE d.inspection_id=i.id),'[]'::jsonb),
        'evidence',(SELECT jsonb_agg(to_jsonb(e)) FROM evidence e WHERE e.inspection_id=i.id),
        'ocr_results',(SELECT jsonb_agg(to_jsonb(o)) FROM ocr_results o WHERE o.inspection_id=i.id)))
        FROM inspections i""")
    op.execute("""INSERT INTO inspection_assessments(id,revision_id,result)
        SELECT gen_random_uuid(),r.id,jsonb_build_object('status',i.compliance_status,
        'legacy',true,'legal_version',i.legal_corpus_version,'review_reason',i.review_reason,
        'findings',COALESCE((SELECT jsonb_agg(to_jsonb(v)) FROM violations v WHERE v.inspection_id=i.id),'[]'::jsonb),
        'references',(SELECT jsonb_agg(to_jsonb(l)) FROM legal_references l WHERE l.inspection_id=i.id),
        'actions',(SELECT jsonb_agg(to_jsonb(c)) FROM corrective_actions c WHERE c.inspection_id=i.id))
        FROM inspections i JOIN declaration_revisions r ON r.inspection_id=i.id WHERE i.compliance_status IS NOT NULL""")


def downgrade():
    # Dropping officer-authored history requires an explicit archive first.
    if op.get_bind().scalar(sa.text("SELECT EXISTS(SELECT 1 FROM declaration_revisions WHERE actor_id IS NOT NULL UNION ALL SELECT 1 FROM officer_decisions UNION ALL SELECT 1 FROM inspection_assessments WHERE actor_id IS NOT NULL)")):
        raise RuntimeError("Archive officer workflow history before downgrade")
    for table in ("officer_decisions", "inspection_assessments", "declaration_revisions"):
        op.drop_table(table)
