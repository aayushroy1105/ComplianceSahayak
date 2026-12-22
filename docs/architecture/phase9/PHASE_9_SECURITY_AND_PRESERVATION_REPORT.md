# Security and preservation

The shadow endpoints require the existing independently bound session and role. POST inherits CSRF and trusted-origin enforcement. Inspection lookup enforces assignment and admin read policy. The API accepts no local path, unbound source or asserted trusted evidence. The path to the research mapping and its checksum are operator configuration. Tests used freshly created PostgreSQL clusters and temporary evidence stores.

Phase 9 can read an existing immutable evidence snapshot. It cannot write one, write shadow history or touch ordinary assessment, violation, decision, audit or lock records. Assignment is rechecked after reading the corpus and evidence. A changed dossier generation causes a retry-required 409. Tests independently checked unauthorized, cross-officer and cross-dossier access and stale evidence. Existing frontend and session flows passed on loopback tests.

The live database and demo were not contacted. The active ruleset, historical uploads, SIH_BACKEND and recovery copy were untouched. Project runtime configuration and existing migrations were not changed. No UI file was edited.

## Git baseline

- Branch `main`, HEAD `e775e81756b037ad56c68145aa9e65aee1159f97`.
- Raw index SHA-256 `4dd4216c2f073aa05b20bf74d25e25f3b4df89303271991b17cf1cd2cbe9aacc`.
- Staged diff SHA-256 `e3fd50c4c50b8e27fc2c8cf6504d47725529773eae0f97ffe34641e66b9a78b6`.
- Unstaged tracked diff SHA-256 `7641fed1b15e67856004cbc392b137383806dc13a1b0a7009cba8ea620c54a70`.
- Opening workspace snapshot records 472 pre-existing untracked files. Hash inventory SHA-256 `d47828ad1d23ba0ba2bf2ac423d670b355fe659f113693c9d0413588438a9e9f`. Only the three listed integration files were edited in place. Removing exactly the Phase 9 lines reproduces their original bytes. All other pre-existing untracked file bytes matched.

No staging, commit, branch change or push ran. [Exact changes](PHASE_9_EXACT_CHANGED_FILES.md)
