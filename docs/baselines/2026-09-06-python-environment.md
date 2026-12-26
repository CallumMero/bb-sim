# BASE-02: Python environment repair and QA

Date: 6 September 2026  
Status: complete. All 322 backend tests passed; no failures, errors or skips. Template validation passed with zero errors.

## Quick delivery sanity check

The selected direction still supports finishing this game: one local spectator product, dependable season rules and saves, a readable viewing experience, then measured narrative/balance improvements and an installable package. Deferring twists, hosting, human-controlled play and a full narrative arc director keeps expansion work from consuming the release.

The main execution risk is delaying player feedback while polishing documents, isolated subsystems or template counts. After BASE-03 restores the frontend, perform an early complete-season browser walkthrough to expose the largest player-facing gaps. Use those findings to prioritise the existing RULE, SAVE, PLAY and UI work. That walkthrough is diagnostic, not premature release acceptance. Continue toward the existing playable slice and milestone gates; avoid a new planning phase or bulk writing before narrative routing works. The 330-template figure remains a planning target, not proof of enjoyable variety.

BASE-02 is justified because a working validation baseline distinguishes environment failures from regressions before gameplay changes. Scope checkboxes and test counts are evidence of specific work, not a percentage estimate of game completion.

## Repair performed

Used the existing Windows environment at `venv/Scripts/python.exe`, Python **3.12.10**, pip **25.0.1**. Confirmed `jsonschema` was absent even though [backend/requirements.txt](../../backend/requirements.txt) already declares it. Installed from that complete requirements file without requesting upgrades of satisfied packages.

| Added package | Version |
|---|---|
| jsonschema | 4.26.0 |
| attrs | 26.1.0 |
| jsonschema-specifications | 2025.9.1 |
| referencing | 0.37.0 |
| rpds-py | 2026.6.3 |

No previously installed package versions changed and none were removed. All twelve declared direct requirements satisfy their version constraints; `pip check` reports no broken requirements. The initial sandbox download was blocked by socket permissions; the approved network retry succeeded. This was an environment restriction, not an unavailable dependency.

No application code, dependency declaration, test assertion, template or save schema changed. The integration affected is the authoring toolkit's existing JSON-schema validator. Current local Python differs from CI's configured 3.11; choosing and reproducing a supported runtime remains BASE-04. This repair does not establish clean-machine reproducibility.

## Commands and results

Run these from the repository root in PowerShell:

```powershell
.\venv\Scripts\python.exe -m pip install --disable-pip-version-check --progress-bar off -r backend/requirements.txt
.\venv\Scripts\python.exe -m pip check
.\venv\Scripts\python.exe scripts/eventkit.py validate
```

Results: installation exit 0; dependency check exit 0; eventkit exit 0, library clean with zero errors. The validator checks the current library, including development twist content; it does not prove release reachability or editorial quality.

The full test command used a dedicated disposable directory outside the repository and an isolated default database path:

```powershell
$env:DATABASE_PATH = '..\..\baseline-backups\2026-09-06-BASE-02\test-default.db'
.\venv\Scripts\python.exe -m pytest backend/tests -q --basetemp '..\..\baseline-backups\2026-09-06-BASE-02\pytest-tmp' --junitxml '..\..\baseline-backups\2026-09-06-BASE-02\pytest.xml' --durations=5
```

The recorded run redirected console output to `pytest.log`. Result: **322 passed in 40.55 seconds**, exit 0. No test selection filters or exclusions were used. JUnit confirms zero failures/errors/skips and a passing `TestValidateClean.test_validate_real_library_is_clean`, the previously failing real-library validation case. The four other eventkit validation cases also pass.

The environment override existed only in the test shell. For a later rerun, use a fresh disposable test directory; pytest owns its `--basetemp` directory. Do not point it at a player-save or recovery-bundle directory containing valuable files.

## Evidence and final review

Local evidence: [QA results](../../../../baseline-backups/2026-09-06-BASE-02/qa.json), [environment inventory and package delta](../../../../baseline-backups/2026-09-06-BASE-02/environment.json), [test log](../../../../baseline-backups/2026-09-06-BASE-02/pytest.log), and [JUnit results](../../../../baseline-backups/2026-09-06-BASE-02/pytest.xml).

Source identity remains HEAD `2eb14db5b1ad2989da77e7687fe2d952e8c93f01` plus the preserved working changes. SHA-256 comparison against BASE-01 confirms all six pre-existing gameplay/content modifications and the original `data/bb_sim.db` are unchanged. The requirements file also stayed unchanged. The implementing assistant reviewed the test XML, dependency inventory, checklist status and evidence links after completion.

Backend validation is now green in this local environment. Frontend startup, browser playability, the selected final-three/jury rules, save migration compatibility, and packaged release acceptance remain open. Next checklist item: **BASE-03**, rebuild frontend dependencies in the active Windows environment.
