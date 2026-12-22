"""Add sealed legal corpus releases and append-only review events."""

from alembic import op
from sqlalchemy import text


revision = "e6b413c9a0f2"
down_revision = "d36f930ea17c"
branch_labels = None
depends_on = None

MEMBERS = ("legal_corpus_members", "legal_corpus_records", "legal_corpus_edges", "legal_corpus_record_artifacts")
TABLES = ("legal_corpus_releases", "legal_corpus_artifacts", *MEMBERS, "legal_corpus_review_events")


def upgrade():
    tables = r"""
CREATE TABLE legal_corpus_releases (
    id UUID NOT NULL,
    sha256 VARCHAR(64) NOT NULL,
    package_sha256 VARCHAR(64) NOT NULL,
    format TEXT NOT NULL,
    classification TEXT NOT NULL,
    activation_supported BOOLEAN DEFAULT false NOT NULL,
    imported_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    imported_by TEXT NOT NULL,
    importer_version TEXT NOT NULL,
    manifest JSONB NOT NULL,
    validation JSONB NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT ck_corpus_release_digest CHECK (sha256 ~ '^[0-9a-f]{64}$' AND package_sha256 ~ '^[0-9a-f]{64}$'),
    CONSTRAINT ck_corpus_research_only CHECK (classification = 'RESEARCH_CANDIDATE' AND NOT activation_supported),
    UNIQUE (sha256)
);

CREATE TABLE legal_corpus_artifacts (
    sha256 VARCHAR(64) NOT NULL,
    byte_count BIGINT NOT NULL,
    PRIMARY KEY (sha256),
    CONSTRAINT ck_corpus_artifact_digest CHECK (sha256 ~ '^[0-9a-f]{64}$' AND byte_count >= 0)
);

CREATE TABLE legal_corpus_members (
    release_id UUID NOT NULL,
    path TEXT NOT NULL,
    sha256 VARCHAR(64) NOT NULL,
    PRIMARY KEY (release_id, path),
    CONSTRAINT ck_corpus_member_relative_path CHECK (path <> '' AND path !~ '(^|/)(\.{1,2}|)(/|$)' AND strpos(path, chr(92)) = 0),
    FOREIGN KEY(release_id) REFERENCES legal_corpus_releases (id) DEFERRABLE INITIALLY DEFERRED,
    FOREIGN KEY(sha256) REFERENCES legal_corpus_artifacts (sha256)
);

CREATE TABLE legal_corpus_records (
    release_id UUID NOT NULL,
    kind TEXT NOT NULL,
    record_id TEXT NOT NULL,
    original JSONB NOT NULL,
    normalized JSONB NOT NULL,
    PRIMARY KEY (release_id, kind, record_id),
    CONSTRAINT ck_corpus_record_kind CHECK (kind IN ('source', 'page', 'provision', 'obligation', 'amendment', 'exemption', 'evidence', 'hindi', 'question', 'quarantine', 'overlay', 'applicability')),
    FOREIGN KEY(release_id) REFERENCES legal_corpus_releases (id) DEFERRABLE INITIALLY DEFERRED
);

CREATE TABLE legal_corpus_edges (
    release_id UUID NOT NULL,
    from_kind TEXT NOT NULL,
    from_id TEXT NOT NULL,
    relation TEXT NOT NULL,
    to_kind TEXT NOT NULL,
    to_id TEXT NOT NULL,
    PRIMARY KEY (release_id, from_kind, from_id, relation, to_kind, to_id),
    FOREIGN KEY(release_id, from_kind, from_id) REFERENCES legal_corpus_records (release_id, kind, record_id),
    FOREIGN KEY(release_id, to_kind, to_id) REFERENCES legal_corpus_records (release_id, kind, record_id),
    FOREIGN KEY(release_id) REFERENCES legal_corpus_releases (id) DEFERRABLE INITIALLY DEFERRED
);

CREATE TABLE legal_corpus_record_artifacts (
    release_id UUID NOT NULL,
    record_kind TEXT NOT NULL,
    record_id TEXT NOT NULL,
    role TEXT NOT NULL,
    artifact_path TEXT NOT NULL,
    PRIMARY KEY (release_id, record_kind, record_id, role, artifact_path),
    FOREIGN KEY(release_id, record_kind, record_id) REFERENCES legal_corpus_records (release_id, kind, record_id),
    FOREIGN KEY(release_id, artifact_path) REFERENCES legal_corpus_members (release_id, path),
    FOREIGN KEY(release_id) REFERENCES legal_corpus_releases (id) DEFERRABLE INITIALLY DEFERRED
);

CREATE TABLE legal_corpus_review_events (
    event_id UUID NOT NULL,
    release_id UUID NOT NULL,
    record_kind TEXT NOT NULL,
    record_id TEXT NOT NULL,
    previous_event_id UUID,
    previous_state TEXT,
    disposition TEXT NOT NULL,
    actor TEXT NOT NULL,
    reviewer_role TEXT NOT NULL,
    occurred_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    reason TEXT NOT NULL,
    citations JSONB NOT NULL,
    artifact_path TEXT,
    PRIMARY KEY (event_id),
    CONSTRAINT uq_corpus_review_target_event UNIQUE (release_id, record_kind, record_id, event_id),
    FOREIGN KEY(release_id, record_kind, record_id, previous_event_id) REFERENCES legal_corpus_review_events (release_id, record_kind, record_id, event_id),
    CONSTRAINT ck_corpus_review_not_self CHECK (previous_event_id IS NULL OR previous_event_id <> event_id),
    CONSTRAINT ck_corpus_review_citations_array CHECK (jsonb_typeof(citations) = 'array'),
    FOREIGN KEY(release_id, record_kind, record_id) REFERENCES legal_corpus_records (release_id, kind, record_id),
    FOREIGN KEY(release_id, artifact_path) REFERENCES legal_corpus_members (release_id, path),
    FOREIGN KEY(release_id) REFERENCES legal_corpus_releases (id)
);


ALTER TABLE remediation_assessments ADD COLUMN corpus_release_id uuid
    REFERENCES legal_corpus_releases (id);
    """
    for statement in tables.strip().rstrip(";").split(";"):
        op.execute(statement)

    op.execute("""
CREATE FUNCTION legal_corpus_reject_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Legal corpus history is immutable';
END;
$$;
    """)

    op.execute("""
CREATE FUNCTION legal_corpus_check_seal() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    PERFORM pg_advisory_xact_lock(844721, 2);
    IF TG_TABLE_NAME <> 'legal_corpus_releases' THEN
        IF EXISTS (SELECT 1 FROM legal_corpus_releases WHERE id = NEW.release_id) THEN
            RAISE EXCEPTION 'Legal corpus release is sealed';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;
    """)
    for table in TABLES:
        op.execute(f"""
            CREATE TRIGGER corpus_immutable BEFORE UPDATE OR DELETE OR TRUNCATE ON {table}
            FOR EACH STATEMENT EXECUTE FUNCTION legal_corpus_reject_mutation()
        """)
    for table in ("legal_corpus_releases", *MEMBERS):
        op.execute(f"""
            CREATE TRIGGER corpus_seal BEFORE INSERT ON {table}
            FOR EACH ROW EXECUTE FUNCTION legal_corpus_check_seal()
        """)


def downgrade():
    # Block concurrent imports and any new assessment references until the decision is made.
    op.execute("SELECT pg_advisory_xact_lock(844721, 2)")
    op.execute("LOCK TABLE " + ", ".join((*TABLES, "remediation_assessments")) + " IN ACCESS EXCLUSIVE MODE")
    bind = op.get_bind()
    if any(bind.scalar(text(f"SELECT EXISTS (SELECT 1 FROM {table})")) for table in TABLES):
        raise RuntimeError("Legal corpus data exists. Retire the release or use a reviewed recovery procedure.")
    op.drop_column("remediation_assessments", "corpus_release_id")
    for table in reversed(TABLES):
        op.drop_table(table)
    op.execute("DROP FUNCTION legal_corpus_check_seal()")
    op.execute("DROP FUNCTION legal_corpus_reject_mutation()")
