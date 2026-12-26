# BASE-01: Preserved starting state

Date: 6 September 2026  
Status: complete; recovery QA passed. This preserves the starting point before implementation. It does not approve the existing tuning, migrate saves or establish a passing game build.

## Recovery bundle

HEAD: `2eb14db5b1ad2989da77e7687fe2d952e8c93f01`.

The verified local bundle is [2026-09-06-BASE-01-verified](../../../../baseline-backups/2026-09-06-BASE-01-verified/manifest.json), outside the application repository at `..\..\baseline-backups\2026-09-06-BASE-01-verified`. Keep this folder when replacing or moving the repository. It is a local recovery copy on the same machine, not an off-device disaster-recovery service. The earlier `2026-09-06-BASE-01` folder is an incomplete QA attempt; use the verified bundle.

The bundle contains:

- `head-source.zip`: the committed source at the full HEAD above, independent of the working checkout.
- `head-to-working.patch`, `staged.patch`, `unstaged.patch`: binary-capable Git diffs preserving the tracked changes and staging distinction. The staged patch is empty; none of these changes was staged.
- `pre-existing-six.patch`: the six gameplay/content modifications kept separately from documentation changes.
- `working-files/`: byte-exact copies of the seven modified tracked files and four untracked scope documents. The manifest's `original_working_files` lists these eleven original files.
- `git-head.txt`, `git-status.txt`, `git-diff-stat.txt`, `workspace-MEMORY.md`, `workspace-AGENTS.md`: attribution and context at capture.
- `saves/bb_sim.db`: a consistent SQLite backup, including the whole universe and season data.
- `manifest.json`: timestamps, file sizes, SHA-256 checksums, Git blob identities, database inventory and QA results.
- `qa-restored-source/` and `qa-restored-save.db`: isolated recovery rehearsal outputs. `capture.py` records the one-time procedure and is not a product backup feature.

The capture also retained two SQLite helper files generated during read-only inspection. They are labelled in `capture_generated_sidecars`, excluded from `original_working_files`, and must not be restored as source or placed beside the restored save. Their WAL was empty; both were removed from the live folder after hash checks. The main save's bytes stayed unchanged.

Environment secrets, tokens, dependency installations and caches were not copied. The source archive contains tracked source/assets, not Git history or a bootable runtime. Rebuild dependencies under BASE-02 through BASE-04 before running a recovered checkout. The database and workspace memory are private local recovery artifacts, not release-package content.

## Attribution of the six existing modifications

These changes predate the completion-plan work. Their original author cannot be proved from an uncommitted diff; the assistant did not implement or approve them during BASE-01. Exact recoverable versions and individual hashes are in the manifest.

| File | Observed change | Integration / later review |
|---|---|---|
| `backend/app/engine/alliances.py` | Adds late-game fracture pressure below a house-size threshold, reduced by alliance stability | Alliance lifecycle and endgame balance |
| `backend/app/engine/voting.py` | Adds house-size input, stronger late campaigning, weaker alliance protection/directives and late threat pressure | Vote probability consumers, tie-break behavior and balance measurements |
| `backend/app/engine/weekly_loop.py` | Passes active house size into eviction voting | Ordinary-week integration; other callers need review |
| `backend/tests/test_season.py` | Changes the alliance-lifecycle scenario seed from 1302 to 1303 | Preserve the scenario; later QA must assess assertion coverage |
| `data/events/alliance/core.json` | Adds three endgame alliance templates, alongside JSON formatting changes | Factuality and production reachability remain open |
| `data/events/eviction/core.json` | Adds two late-game eviction templates, alongside JSON formatting changes | Factuality and production reachability remain open |

The separate README change and four untracked planning documents belong to the preceding project review and scope work. BASE-01 did not merge, commit, discard or retune any of the six modifications. No application dependency, save schema or gameplay integration point was changed.

## Save discovery and state

The application resolves `DATABASE_PATH` from the process environment or root `.env`, falling back to `data/bb_sim.db`. Inspection read only the database-path setting and did not print credentials or initialise the application. The effective path was `data/bb_sim.db` from `.env`.

A workspace scan for `.db`, `.sqlite`, `.sqlite3` and SQLite sidecars, excluding dependency/build/cache folders, found one original database: `data/bb_sim.db` (421,888 bytes). The planned `%LOCALAPPDATA%\BB-Sim` save directory does not exist yet. Arbitrary external drives, browser storage and saves created under unrelated launch environments were not audited.

The backup used SQLite's backup API from a read-only source connection and a consistent read transaction. No raw live-file copy, application startup, schema migration or season advancement was used.

| Preserved database evidence | Result |
|---|---|
| `schema_version` table | Version 8; SQLite `user_version` is 0, so it is not the application migration version |
| Seasons | 9 total: 5 active and 4 setup, all at week 0 |
| Season-local houseguests | 46 |
| Persistent global houseguests | 28 |
| Relationships | 364 |
| Completed season appearances, weeks, events, snapshots | 0 in each table |
| `PRAGMA integrity_check` | `ok` |
| `PRAGMA foreign_key_check` | No violations |
| Logical SQL-dump SHA-256 | `47f5897f146b2fa178eb091f78296a950a490cace8a2be96bbbfc1efbe0f283b` |

Every table count is recorded in the manifest. These are preserved records, not nine completed or proven-playable seasons. The older schema is useful evidence for SAVE-12 migration testing; BASE-01 intentionally leaves it unchanged. UI resume behavior and archive correctness remain untested here.

## Recovery procedure

Restore into a new empty directory, keeping the live checkout and save untouched until recovery is reviewed.

1. Verify bundle files against `manifest.json` → `artifact_sha256`. That inventory covers the capture artifacts, excluding the manifest itself and the extracted source rehearsal directory. Later notes may be outside the inventory.
2. Extract `head-source.zip` into the new directory. For patch-based recovery, run `git apply --check <absolute path to head-to-working.patch>` there, then `git apply <same patch>`. This restores tracked changes to HEAD. Use only the combined patch once; do not also apply its staged/unstaged components.
3. Copy each path listed in `original_working_files` from `working-files/` over the corresponding path in that new directory. This supplies the untracked documents and restores exact Windows file bytes. Verify their SHA-256 values against `working_files` in the manifest. Never copy `capture_generated_sidecars`.
4. Copy `saves/bb_sim.db` to a new recovery save path, with no old WAL/SHM files beside it. Verify its SHA-256 against `database.backup_sha256`, then run SQLite integrity and foreign-key checks. Keep the original backup unchanged before testing migrations.
5. Configure the recovered application to use that copied database, not the live save. Recreate local configuration without publishing credentials and repair dependencies before launch. The baseline scope checklist predates the BASE-01 check-off, as expected for a starting-state snapshot.

## QA and completion evidence

PASS: the combined binary patch applied to an isolated extraction of HEAD; all seven modified tracked files matched their captured Git blob identities. A first rehearsal exposed a CRLF/LF comparison mismatch; the final check applies Git's path-specific normalization and separately verifies raw file bytes, so neither check hides a lost change.

PASS: all eleven original working-file copies restored byte-for-byte. The six existing gameplay/content files and original database remained unchanged. Read-only inspection's empty helper files were cleaned up separately.

PASS: source transaction, backup and independently reopened restored database had identical table counts, integrity results, foreign-key results and logical dump hashes. This proves database recovery at the SQLite level; it does not claim current-application compatibility with schema version 8.

PASS: final manifest/checklist/link review records only BASE-01 as newly complete. Review and recovery were performed by the implementing assistant. No game-engine suite, dependency repair, browser acceptance test or migration test was run for this preservation-only item.

Next: **BASE-02**, repair the Python environment from declared requirements and rerun the full backend/template validation.
