# Legal corpus persistence

Migration `e6b413c9a0f2` follows `d36f930ea17c`. The imported release is a
research candidate. The Pass 1.1 release digest is pinned in the offline
importer. The existing officer and active ruleset paths use their existing
models and workflow.

| Table | Stored identity and links |
| --- | --- |
| `legal_corpus_releases` | Deterministic UUID and unique release SHA-256, package inventory digest, format, manifest, validation report, importer version, and import actor/time. |
| `legal_corpus_artifacts` | SHA-256 and byte count, shared across releases. |
| `legal_corpus_members` | Release and namespaced path mapped to an artifact digest. The namespaces are `package/`, `release/`, and `supplemental/`. |
| `legal_corpus_records` | Release, record kind and original ID. Separate original and normalized research data. Pages use source ID and one-based physical page index. |
| `legal_corpus_edges` | Typed source and target links within one release. These include direct and counterpart citations, amendment citation and predecessor links, obligation and exemption links, evidence links, and question links. |
| `legal_corpus_record_artifacts` | Release-scoped links from a record to a member. Includes PDF, selected and alternate text, and supplemental source roles. |
| `legal_corpus_review_events` | Append-only review records with actor, role, disposition, reason, structured citations, prior state or event, and optional artifact member. Previous event references use the same release and record. |
| `remediation_assessments.corpus_release_id` | Nullable foreign key for future candidate assessments. Historical rows use NULL. |

The importer stores exact package members, canonical staging output, and the
two supplemental PDFs. Original package and staging paths are recorded
relative to their namespaces. Raw source files remain recoverable from the
artifact store. Source text and provenance retain the distinct document
dates and the stated confidence scope. Compound operations and proposed
overlays retain their accepted Pass 1.1 review status.

## Storage and import

The store uses `<root>/<sha256>`. Set
`COMPLIANCESAHAYAK_LEGAL_SOURCE_STORE` or pass `--store`. The CLI default is
`~/Library/Application Support/ComplianceSahayak/legal-sources`. Use a
dedicated directory outside the repository, Downloads, and dossier storage
with permissions restricted to the importing operator. The store publishes a
verified temporary file by an exclusive hard link and syncs the file and
directory. Concurrent identical publication checks existing bytes. Reading
an object checks its SHA-256. Existing corrupt files require a reviewed
recovery action.

This pass's CLI requires a locally provisioned disposable target. Use a
high port on `127.0.0.1`, a unique isolated database with a
`corpus_pass2_` prefix, and database comment
`ComplianceSahayak disposable legal corpus`. Set the comment only on a
database created for this work. Verify database name, server port and
comment before running Alembic. Set all `POSTGRES_*` values explicitly
for migrations. The corpus CLI receives its own URL and checks the live
target identity before any writes.

From `apps/backend`, after applying the migration on that target:

```sh
sources="$(cd ../.. && pwd)/local/legal-sources"
package="$sources/ComplianceSahayak_Legal_Rulebook_Package"
./venv/bin/python -m app.services.legal_corpus_import \
  --database-url "$CORPUS_DISPOSABLE_URL" --actor "local-research-import" \
  --staging "$sources/ComplianceSahayak_Legal_Rulebook_Import_Staging_Pass1_1" \
  --package "$package" --zip "${package}_CLEAN.zip" --store "$CORPUS_ARTIFACT_ROOT"
```

Inspect membership with a read-only query:

```sql
SELECT m.path, m.sha256, a.byte_count
FROM legal_corpus_members m
JOIN legal_corpus_artifacts a USING (sha256)
WHERE m.release_id = '900b1047-c3e9-5292-bc96-d59589f7eaa1'
ORDER BY m.path;
```

Read and verify a selected object with
`LegalSourceStore(Path(root)).read(digest)` from
`app.services.legal_source_store`. Match the manifest and member digests
against the accepted release. Exact replay verifies database records and
existing artifact bytes, even when the prior import succeeded.

## Transactions and recovery

An advisory transaction lock serializes imports. Composite foreign keys
enforce release scope. The transaction inserts the release row last and
seals its member and record set. Database triggers reject updates, deletions
and truncation. Review events may append after sealing. Keep application
roles separate from the database owner in any future deployment.

Back up the database and dedicated object store together. Restore both into
an isolated database and root, then replay the importer to verify records and
bytes. A failed import can leave verified unreferenced artifacts. Replay can
reuse those artifacts after the transaction defect is resolved. Downgrade
refuses to delete corpus or review data. Retaining or retiring a release and
recovering its data requires a separately reviewed procedure.
