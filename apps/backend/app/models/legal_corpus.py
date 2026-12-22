"""Immutable corpus tables. Record kinds share the same release-scoped identity."""

from sqlalchemy import (BigInteger, Boolean, CheckConstraint, Column, DateTime, ForeignKey, ForeignKeyConstraint,
                        Integer, String, Table, Text, UniqueConstraint, false, func)
from sqlalchemy.dialects.postgresql import JSONB, UUID

from app.db.base import Base


metadata = Base.metadata
DIGEST = "^[0-9a-f]{64}$"
KINDS = ("source", "page", "provision", "obligation", "amendment", "exemption", "evidence",
         "hindi", "question", "quarantine", "overlay", "applicability")
release = Table(
    "legal_corpus_releases", metadata,
    Column("id", UUID, primary_key=True),
    Column("sha256", String(64), nullable=False, unique=True),
    Column("package_sha256", String(64), nullable=False),
    Column("format", Text, nullable=False),
    Column("classification", Text, nullable=False),
    Column("activation_supported", Boolean, nullable=False, server_default=false()),
    Column("imported_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("imported_by", Text, nullable=False),
    Column("importer_version", Text, nullable=False),
    Column("manifest", JSONB, nullable=False),
    Column("validation", JSONB, nullable=False),
    CheckConstraint(f"sha256 ~ '{DIGEST}' AND package_sha256 ~ '{DIGEST}'", name="ck_corpus_release_digest"),
    CheckConstraint("classification = 'RESEARCH_CANDIDATE' AND NOT activation_supported", name="ck_corpus_research_only"),
)
artifact = Table(
    "legal_corpus_artifacts", metadata,
    Column("sha256", String(64), primary_key=True),
    Column("byte_count", BigInteger, nullable=False),
    CheckConstraint(f"sha256 ~ '{DIGEST}' AND byte_count >= 0", name="ck_corpus_artifact_digest"),
)


def release_id():
    # A release is inserted last, sealing its members within the same transaction.
    return Column("release_id", UUID, ForeignKey(release.c.id, deferrable=True, initially="DEFERRED"),
                  primary_key=True)


def member_fk(column="artifact_path"):
    return ForeignKeyConstraint(["release_id", column],
                                ["legal_corpus_members.release_id", "legal_corpus_members.path"])


def record_fk(prefix):
    return ForeignKeyConstraint(["release_id", f"{prefix}_kind", f"{prefix}_id"],
                                ["legal_corpus_records.release_id", "legal_corpus_records.kind",
                                 "legal_corpus_records.record_id"])


member = Table(
    "legal_corpus_members", metadata, release_id(),
    Column("path", Text, primary_key=True),
    Column("sha256", String(64), ForeignKey(artifact.c.sha256), nullable=False),
    CheckConstraint("path <> '' AND path !~ '(^|/)(\\.{1,2}|)(/|$)' AND strpos(path, chr(92)) = 0",
                    name="ck_corpus_member_relative_path"),
)
record = Table(
    "legal_corpus_records", metadata, release_id(),
    Column("kind", Text, primary_key=True),
    Column("record_id", Text, primary_key=True),
    Column("original", JSONB, nullable=False),
    Column("normalized", JSONB, nullable=False),
    CheckConstraint(f"kind IN ({', '.join(repr(kind) for kind in KINDS)})", name="ck_corpus_record_kind"),
)
edge = Table(
    "legal_corpus_edges", metadata, release_id(),
    Column("from_kind", Text, primary_key=True),
    Column("from_id", Text, primary_key=True),
    Column("relation", Text, primary_key=True),
    Column("to_kind", Text, primary_key=True),
    Column("to_id", Text, primary_key=True),
    record_fk("from"), record_fk("to"),
)
record_artifact = Table(
    "legal_corpus_record_artifacts", metadata, release_id(),
    Column("record_kind", Text, primary_key=True),
    Column("record_id", Text, primary_key=True),
    Column("role", Text, primary_key=True),
    Column("artifact_path", Text, primary_key=True),
    record_fk("record"), member_fk(),
)
review_event = Table(
    "legal_corpus_review_events", metadata,
    Column("event_id", UUID, primary_key=True),
    Column("release_id", UUID, ForeignKey(release.c.id), nullable=False),
    Column("record_kind", Text, nullable=False),
    Column("record_id", Text, nullable=False),
    Column("previous_event_id", UUID),
    Column("previous_state", Text),
    Column("disposition", Text, nullable=False),
    Column("actor", Text, nullable=False),
    Column("reviewer_role", Text, nullable=False),
    Column("occurred_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("reason", Text, nullable=False),
    Column("citations", JSONB, nullable=False),
    Column("artifact_path", Text),
    UniqueConstraint("release_id", "record_kind", "record_id", "event_id", name="uq_corpus_review_target_event"),
    ForeignKeyConstraint(["release_id", "record_kind", "record_id", "previous_event_id"],
                         ["legal_corpus_review_events.release_id", "legal_corpus_review_events.record_kind",
                          "legal_corpus_review_events.record_id", "legal_corpus_review_events.event_id"]),
    CheckConstraint("previous_event_id IS NULL OR previous_event_id <> event_id", name="ck_corpus_review_not_self"),
    CheckConstraint("jsonb_typeof(citations) = 'array'", name="ck_corpus_review_citations_array"),
    record_fk("record"), member_fk(),
)
