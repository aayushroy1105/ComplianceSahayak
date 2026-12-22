"""Append-only snapshots of candidate assessments and their evidence."""

from uuid import uuid4

from sqlalchemy import Column, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID

from app.db.base import Base


class RemediationAssessment(Base):
    __tablename__ = "remediation_assessments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    inspection_id = Column(UUID(as_uuid=True), ForeignKey("inspections.id"), nullable=False, index=True)
    actor_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    content_sha256 = Column(String(64), nullable=False)
    snapshot = Column(JSONB, nullable=False)
    corpus_release_id = Column(UUID(as_uuid=True), ForeignKey("legal_corpus_releases.id"))
