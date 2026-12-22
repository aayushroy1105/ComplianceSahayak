# Rule registry schema

| Record | Identity and required fields |
| --- | --- |
| Release pin | Research release ID and SHA-256. Pass 7.2.2 also retains parent corpus ID/digest and ZIP and manifest hash. |
| Rule version | Stable rule ID, candidate ID, immutable version label, predecessor, verbatim supplied text, exact citation set and optional amendment source citations. |
| Citation | Exact source ID, source SHA-256, provision or clause, and one or more one-based physical pages. The source resolver is release scoped. |
| Scope | Event basis, jurisdiction, commodity, actor, named triggering facts, evidence needs, exemption fact keys, negative conditions and boundary conditions. |
| Version interval | Publication date, commencement date, inclusive effective start, exclusive end, and unresolved transition marker. A null start or unknown commencement/publication is unresolved. A null end permits an open-ended interval. |
| Review metadata | Governance stage, unresolved question IDs and quarantine IDs. No stage string is authorization. |
| Assessment preparation | Release pin, dossier/product/package/source revision binding, selected version if available, outcome enum, reason and used evidence IDs. |

Fixed tuples and frozen Pydantic models keep the Python contracts immutable. Duplicate rule/version pairs and missing or cyclic predecessor links fail validation. Use different version labels for distinct texts under a common rule identity. Candidate IDs are preserved from the source. The mapping leaves production rule IDs and binding compilation to controlled integration. Existing candidate granularity sometimes overlaps or groups multiple duties.

The machine-readable mapping preserves original research text and assertions, including questionable precursors and versions. A citation check confirms source bytes and page bounds. It does not certify clause interpretation, original-language alignment, date selection or item-wide semantic support. The mapping is a research index. It contains no executable conditions.
