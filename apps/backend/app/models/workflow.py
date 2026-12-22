"""Immutable dossier history. Each decision references the assessment and its input."""
import uuid

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from app.db.base import Base


class DeclarationRevision(Base):
    __tablename__ = "declaration_revisions"
    __table_args__ = (UniqueConstraint("inspection_id", "number"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    inspection_id = Column(UUID(as_uuid=True), ForeignKey("inspections.id"), nullable=False)
    number = Column(Integer, nullable=False)
    actor_id = Column(UUID(as_uuid=True), ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    data = Column(JSONB, nullable=False)


class Assessment(Base):
    __tablename__ = "inspection_assessments"
    __table_args__ = (UniqueConstraint("revision_id", "evidence_revision", "legal_version", name="uq_assessment_versioned_input"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    revision_id = Column(UUID(as_uuid=True), ForeignKey("declaration_revisions.id"), nullable=False)
    evidence_revision = Column(Integer)
    legal_version = Column(String(120))
    actor_id = Column(UUID(as_uuid=True), ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    result = Column(JSONB, nullable=False)


class LegalRuleset(Base):
    __tablename__ = "legal_ruleset"

    id = Column(Integer, primary_key=True)
    version = Column(String(120), nullable=False)
    activated_versions = Column(JSONB, nullable=False)


class OfficerDecision(Base):
    __tablename__ = "officer_decisions"
    __table_args__ = (UniqueConstraint("inspection_id", "sequence", name="uq_decision_sequence"),)

    inspection_id = Column(UUID(as_uuid=True), ForeignKey("inspections.id"), nullable=False)
    sequence = Column(Integer, nullable=False)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    assessment_id = Column(UUID(as_uuid=True), ForeignKey("inspection_assessments.id"), nullable=False, index=True)
    officer_id = Column(UUID(as_uuid=True), ForeignKey("officers.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    outcome = Column(String(20), nullable=False)
    reason = Column(String(64))
    explanation = Column(String)


class ExtractionAttempt(Base):
    __tablename__ = "extraction_attempts"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    inspection_id = Column(UUID(as_uuid=True), ForeignKey("inspections.id"), nullable=False, index=True)
    actor_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    evidence_revision = Column(Integer, nullable=False)
    status = Column(String(16), nullable=False)
    details = Column(JSONB, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
