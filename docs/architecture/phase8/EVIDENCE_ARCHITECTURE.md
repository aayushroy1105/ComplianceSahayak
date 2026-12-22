# Evidence architecture

Every `Evidence` item has a unique ID, dossier/product/package/revision binding, typed kind, fact key, observed timestamp with offset, artifact SHA-256 and verification state. Optional lot, listing and seller identifiers refine the same identity. A verified record names its verifier. A production adapter must obtain identity, bytes and attestations from trusted stores, never directly from mutable client claims.

| Kind | Evidence record and limits |
| --- | --- |
| PACKAGE_PHOTO | Original image artifact and reviewed fact. Persist image side, panel and crop/locator in the originating system. A photo proves only what is visible with suitable capture context. |
| OCR | Derived artifact hash and upstream image hash. Require OCR coordinates, model version and scores in the originating revision. Non-detection is missing evidence and cannot encode a false assertion. |
| OFFICER_OBSERVATION | Attested report, fact and observed time. Keep author and exact source locator in the trusted originating record. |
| MEASUREMENT | Strict number, unit, instrument and calibration ID. Record sampling protocol, environmental conditions and uncertainty before using in a future legal evaluation. |
| CALIBRATION | Instrument and validity dates, bound and artifact-hashed. Matching calibration is required on the measurement date. |
| REGISTRATION | Verified certificate or registry capture and fact. Keep issuer, certificate reference, issue date and cancellation/version history in its evidentiary artifact. |
| TRANSACTION | Verified invoice/order/receipt artifact and fact. Preserve event role, SKU/lot and transaction-date evidence. |
| LISTING_CAPTURE | Verified capture and fact. Bind listing and seller identity when applicable and preserve URL, captured interaction and event time. |
| ACTOR_IDENTITY | Verified record of identified actor and role. Reconcile holder, seller, manufacturer, importer and other actors separately. |
| JURISDICTION_DOCUMENT | Verified appointment/delegation or other jurisdictional record and fact. Confirm event, date, location and authority. |
| EXEMPTION | Affirmative verified fact backed by source artifact. Technical completeness leaves the legal exemption decision to a future authorized evaluator. |

The preflight binds the exact snapshot, filters evidence by scope/time and required kind, rejects duplicate evidence IDs, detects contradictory verified values for a fact and verifies source hashes. Values for document/observation kinds are strict scalar observations. Their detailed artifacts stay in the source store. Equivalent units, signed attestation, authenticated captures and function-specific payload schemas remain adapter and qualification work. The contract performs no legal absence inference and no binary legal interpretation.
