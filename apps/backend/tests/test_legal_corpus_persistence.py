"""Run persistence checks with explicit disposable databases and real release bytes."""

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.models import legal_corpus as db
from app.services import legal_corpus_import as importer
from app.services.legal_source_store import LegalSourceStore


def test_source_store_atomic_replay_corruption_and_traversal(tmp_path):
    store = LegalSourceStore(tmp_path / "assets")
    data = b"synthetic legal artifact"
    checksum = importer.digest(data)
    with pytest.raises(ValueError, match="input hash mismatch"):
        store.put(checksum, b"invalid")
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda _: store.put(checksum, data), range(2)))
    assert store.read(checksum) == data
    assert list(store.root.iterdir()) == [store.path(checksum)]
    with pytest.raises(ValueError, match="Invalid legal artifact SHA-256"):
        store.read("../bad")
    store.path(checksum).write_bytes(b"bad")
    with pytest.raises(ValueError, match="corrupted"):
        store.put(checksum, data)
    assert store.path(checksum).read_bytes() == b"bad"
    with pytest.raises(ValueError, match="unavailable"):
        store.read("0" * 64)


@pytest.mark.parametrize("url", [
    "postgresql+psycopg2://postgres@127.0.0.1:5432/corpus_pass2_fresh",
    "postgresql+psycopg2://postgres@localhost:55723/corpus_pass2_fresh",
    "postgresql+psycopg2://postgres@127.0.0.1:55723/compliance_demo",
    "postgresql+psycopg2://postgres@127.0.0.1:55723/corpus_pass2_fresh?host=another-host",
])
def test_unsafe_target_rejected(url):
    with pytest.raises(ValueError, match="explicit loopback"):
        importer.disposable_url(url)


def test_release_manifest_rejects_extra_bytes(tmp_path):
    (tmp_path / "release_manifest.json").write_bytes(b'{"release_sha256":"synthetic"}\n\n')
    with pytest.raises(ValueError, match="manifest bytes are not canonical"):
        importer.verify_inputs(tmp_path, None, None, None)


@pytest.fixture(scope="module")
def material():
    path = os.getenv("PASS2_ARTIFACT_STORE")
    if not path:
        pytest.skip("Explicit disposable Pass 2 targets required")
    downloads = importer.ROOT / "local/legal-sources"
    package = downloads / "ComplianceSahayak_Legal_Rulebook_Package"
    verified = importer.verify_inputs(downloads / "ComplianceSahayak_Legal_Rulebook_Import_Staging_Pass1_1",
                                      package, downloads / (package.name + "_CLEAN.zip"), importer.ROOT)
    return importer.materialize(*verified), LegalSourceStore(Path(path))


def target(name):
    base = importer.disposable_url(os.environ["PASS2_DATABASE_URL"])
    return base.set(database=f"corpus_pass2_{name}")


def verify_sql_failure(conn, sql, match):
    with pytest.raises(DBAPIError, match=match), conn.begin_nested():
        conn.execute(text(sql))


def test_concurrent_import_replay_and_assessment_reference(material):
    data, store = material
    url = target("existing")
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: importer.persist(url, store, data, "synthetic-fixture"), range(2)))
    assert sorted(result["status"] for result in results) == ["IMPORTED", "REPLAY_VERIFIED"]
    engine = create_engine(url)
    with engine.begin() as conn:
        importer.assert_target(conn, url)
        assert conn.scalar(select(func.count()).select_from(db.review_event)) == 0
        assert conn.scalar(select(func.count()).select_from(db.release)) == 1
        assert dict(conn.execute(select(db.record.c.kind, func.count()).group_by(db.record.c.kind)).all()) == importer.EXPECTED
        assert conn.scalar(text("SELECT corpus_release_id IS NULL FROM remediation_assessments"))
        release_id = data[0]["id"]
        conn.execute(text("""
            INSERT INTO remediation_assessments (id, inspection_id, actor_id, content_sha256, snapshot, corpus_release_id)
            SELECT :id, inspection_id, actor_id, content_sha256, snapshot, :release_id
            FROM remediation_assessments WHERE corpus_release_id IS NULL
        """), {"id": uuid4(), "release_id": release_id})
        assert conn.scalar(text("SELECT count(*) FROM remediation_assessments WHERE corpus_release_id = :id"),
                           {"id": release_id}) == 1
        assert conn.scalar(text("SELECT count(*) FROM inspection_assessments")) == 1
    engine.dispose()


def test_all_immutable_tables_and_review_target_scope(material):
    data, _ = material
    url = target("fresh")
    engine = create_engine(url)
    with engine.begin() as conn:
        importer.assert_target(conn, url)
        release_id = data[0]["id"]
        source_digest = conn.scalar(select(db.member.c.sha256).where(
            db.member.c.path == "release/release_manifest.json", db.member.c.release_id == release_id))
        assert importer.digest(material[1].read(source_digest)) == source_digest
        event = dict(release_id=release_id, record_kind="question", record_id="UQ-006", disposition="OPEN",
                     actor="fixture", reviewer_role="technical", reason="Synthetic append test",
                     citations=[{"source_id": "SRC-029", "page": 24}], artifact_path="release/hindi_comparison.json")
        first = uuid4()
        conn.execute(db.review_event.insert(), {**event, "event_id": first})
        conn.execute(db.review_event.insert(), {**event, "event_id": uuid4(), "previous_event_id": first})
        with pytest.raises(IntegrityError), conn.begin_nested():
            conn.execute(db.review_event.insert(), {**event, "event_id": uuid4(), "record_id": "UQ-005",
                                                     "previous_event_id": first})
        for table in (db.release, db.artifact, db.member, db.record, db.edge, db.record_artifact, db.review_event):
            name = table.name
            key = table.primary_key.columns.values()[0].name
            for sql in (f"UPDATE {name} SET {key} = {key}", f"DELETE FROM {name}", f"TRUNCATE {name} CASCADE"):
                verify_sql_failure(conn, sql, "history is immutable")
        verify_sql_failure(conn, f"""INSERT INTO legal_corpus_records VALUES
            ('{release_id}', 'question', 'UQ-new', '{{}}', '{{}}')""", "release is sealed")
        verify_sql_failure(conn, f"""INSERT INTO legal_corpus_review_events
            (event_id, release_id, record_kind, record_id, disposition, actor, reviewer_role, reason, citations)
            VALUES ('{uuid4()}', '{release_id}', 'question', 'UQ-missing', 'OPEN', 'fixture', 'technical', 'fixture', '[]')
            """, "violates foreign key constraint")
        # A key may not resolve to an existing record in a different release.
        other_release = uuid4()
        with pytest.raises(IntegrityError), conn.begin_nested():
            conn.execute(db.record.insert(), dict(release_id=other_release, kind="question", record_id="UQ-006",
                                                  original={}, normalized={}))
            conn.execute(db.edge.insert(), dict(release_id=other_release, from_kind="question", from_id="UQ-006",
                                                relation="TEST", to_kind="source", to_id="SRC-029"))
    engine.dispose()


def test_failed_import_rolls_back_and_keeps_artifact_bytes(material, tmp_path):
    (release, objects, tables, counts), _ = material
    store = LegalSourceStore(tmp_path / "rollback")
    broken = {**tables, db.edge: [{**tables[db.edge][0], "to_kind": "source", "to_id": "SRC-absent"}]}
    url = target("rollback")
    with pytest.raises(IntegrityError):
        importer.persist(url, store, (release, objects, broken, counts), "synthetic-fixture")
    engine = create_engine(url)
    with engine.connect() as conn:
        importer.assert_target(conn, url)
        assert all(conn.scalar(select(func.count()).select_from(table)) == 0 for table in (*tables, db.release, db.artifact))
    assert len(list(store.root.iterdir())) == len(objects)
    engine.dispose()


def test_conflicting_identity_is_rejected(material):
    (release, objects, tables, counts), store = material
    url = target("conflict")
    importer.persist(url, store, material[0], "synthetic-fixture")
    conflict = ({**release, "package_sha256": "0" * 64}, objects, tables, counts)
    with pytest.raises(ValueError, match="Conflicting legal corpus release identity or digest"):
        importer.persist(url, store, conflict, "synthetic-fixture")
    assert importer.persist(url, store, material[0], "synthetic-fixture")["status"] == "REPLAY_VERIFIED"
