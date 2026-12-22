"""Track active evidence and preserve archived photographs."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "94ec2c35b4b0"
down_revision = "82cb3a94df10"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("inspection_images", sa.Column("added_revision", sa.Integer()))
    op.add_column("inspection_images", sa.Column("archived_revision", sa.Integer()))
    op.add_column("inspection_images", sa.Column("uploaded_by", UUID()))
    op.create_foreign_key("fk_inspection_images_uploader", "inspection_images", "users", ["uploaded_by"], ["id"])
    op.create_check_constraint("ck_inspection_image_revisions", "inspection_images",
                               "(added_revision IS NULL OR added_revision > 0) AND "
                               "(archived_revision IS NULL OR (archived_revision > 0 AND "
                               "(added_revision IS NULL OR archived_revision > added_revision)))")


def downgrade():
    if op.get_bind().scalar(sa.text("""
        SELECT EXISTS (SELECT 1 FROM inspection_images
                       WHERE archived_revision IS NOT NULL OR added_revision IS NOT NULL OR uploaded_by IS NOT NULL)
    """)):
        raise RuntimeError("Archive image lifecycle metadata before downgrade")
    op.drop_constraint("ck_inspection_image_revisions", "inspection_images")
    op.drop_constraint("fk_inspection_images_uploader", "inspection_images")
    for name in ("uploaded_by", "archived_revision", "added_revision"):
        op.drop_column("inspection_images", name)
