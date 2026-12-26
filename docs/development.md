# Development setup and quality gate

The supported development baseline is declared in [toolchain.json](../toolchain.json): Python 3.12.10, Node 24.13.1 and npm 11.8.0. `.python-version` and `.nvmrc` mirror it for CI/version managers; frontend engines reject incompatible installs. Docker recipes use the same Python/Node versions. Windows is the player target; Linux is an additional CI/developer target, not a promised player platform.

## Install and check

Run from the repository root in PowerShell after installing the declared Python and Node versions:

```powershell
py -3.12 -m venv venv
.\venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
npm ci --prefix frontend --no-audit --no-fund
.\venv\Scripts\python.exe scripts/check_environment.py
.\venv\Scripts\python.exe scripts/quality_gate.py
```

The Python checker verifies the exact patch version as well as every locked dependency. In bash, use `python3.12 -m venv .venv` and `.venv/bin/python` in place of the Windows Python executable. Use separate checkouts when switching Windows/WSL; never reuse `node_modules` or a venv across operating systems. `npm ci` recreates dependencies from the committed lockfile, including native binaries and launchers. Do not delete the lockfile to repair an install.

`backend/requirements.txt` remains a compatibility entry point for the developer lock. Players/package builds install **requirements-runtime.txt** only. Runtime includes the server, engine/model dependencies, WebSocket support and jsonschema for the authoring validator. Development adds tests, the HTTP test client, lint/type tools and packaging metadata tooling. Uvicorn uses its base HTTP implementation; optional `standard` accelerators/reload tools are not required for correctness. The old development venv may still contain unrelated packages; a clean runtime install does not inherit them.

## Local services

Backend: copy `.env.example` to root `.env`, set a local producer guard key, then run `venv\Scripts\python -m uvicorn backend.app.main:app --reload --port 8000`. Back up existing saves before initialisation/migration; use an absolute disposable `DATABASE_PATH` for experiments. Avoid printing or publishing `.env` contents.

Frontend: place `VITE_PRODUCER_API_KEY` with the matching local key in `frontend/.env.local`, or set it in the shell that starts Vite. Optional `VITE_API_BASE_URL` and `VITE_WS_BASE_URL` also belong there. Root `.env` is not automatically the frontend's environment file. Run `npm run dev --prefix frontend`; this project's configured URL is `http://localhost:3000`. The Vite key is a local guard, not a secret against someone who controls the client. It does not turn the current app into a public hosted service.

Vite variables are embedded at build time. Changing a container's environment after a frontend build does not rewrite its URLs. Docker is an optional developer recipe; the selected player package/launcher is still SHIP work.

## Required checks and evidence

`scripts/quality_gate.py` runs environment validation, pip check, Ruff on backend/scripts, fresh-cache mypy on `backend/app`, full backend pytest, eventkit validation, frontend lint and TypeScript/Vite build. Each command's real exit code is recorded; any failure, missing executable or source change during checking makes the overall gate fail. Mypy still uses the diagnostic exclusions in `pyproject.toml`; this is not a claim of strict typing across tests and tools.

Default evidence goes into a new ignored `.quality/<UTC timestamp>/` directory. `--output <new directory>` selects another destination; existing directories are rejected. Reports contain HEAD, working-diff hash, source-file hashes, commands, exit codes and timing. Test databases and mypy caches are isolated there. Logs and JUnit results are retained. Do not edit source while the gate runs. Reporting/checklist-only updates after a successful run need documentation QA; runtime changes require affected checks again.

Gate builds explicitly use `http://localhost:8000/api`, `ws://localhost:8000` and an empty frontend producer key. These override local frontend environment files so retained builds contain no developer key and can be compared with clean-checkout builds. Launcher/runtime key provisioning and configurable package URLs remain SHIP work.

CI runs this same gate on Windows and Ubuntu for pushes, pull requests and manual dispatch, plus a Windows runtime-only job. Uploads retain logs/JUnit/source identity and a successful frontend build, excluding test databases. Repository branch protection must require `Quality (windows-latest)`, `Quality (ubuntu-24.04)` and `Runtime only (Windows)` before merging a release candidate. Adding workflow code alone does not prove a remote run passed or that branch protection is enabled.

## Runtime-only verification

Create a separate empty venv, install `backend/requirements-runtime.txt`, then use its Python to run `scripts/runtime_smoke.py`. The smoke rejects installed developer tools, validates the templates, starts the real HTTP server on loopback with temporary storage, creates a seeded 12-person season and runs it to a winner. It stops the server and discards only its own temporary directory. This proves runtime dependency coverage, not installer/offline/platform acceptance.

## Dependency and toolchain updates

1. Work in a fresh update venv/check-out and preserve the current locks and evidence. Change direct dependencies in `backend/requirements-runtime.in` or `requirements-dev.in` intentionally.
2. Resolve with `python -m pip install --upgrade -r backend/requirements-runtime.in -r backend/requirements-dev.in`. This step deliberately selects newer packages; routine installs always use the pinned `.txt` files.
3. Run `python scripts/lock_dependencies.py` in that resolved environment. It pins only each direct dependency's transitive closure and rejects unsatisfied constraints/extras. It does not freeze unrelated packages such as stale LLM SDKs. Locks are generated for Python 3.12 on Windows; Windows and Linux CI must both pass before accepting updated locks. Platform-specific changes require explicit review.
4. Install both runtime and developer locks into separate empty venvs; run pip check, runtime smoke and the full quality gate. Review the package delta, licences where needed, and test results. Do not accept an update merely because resolution succeeds.
5. For frontend updates, intentionally edit/update `package.json` and `package-lock.json` together using the declared npm, then verify a fresh `npm ci`, lint/build and relevant browser journeys.
6. For a Python/Node/npm update, change `toolchain.json`, `.python-version`, `.nvmrc`, frontend engines/packageManager/lock metadata, both Docker base tags, npm setup in CI and these instructions together. Rebuild clean environments and run both CI platforms. Docker tags identify versions, not immutable image digests; exact-artifact packaging remains SHIP work.

Use [issue/evidence conventions](agents/issue-tracker.md) for failures. The [completion checklist](product-completion-checklist.md) controls release readiness; old roadmap checkmarks do not override it.
