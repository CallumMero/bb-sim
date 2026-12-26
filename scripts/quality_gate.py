"""Run the same required checks locally and in CI; retain identifiable evidence."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def check_environment(output: Path) -> dict[str, str]:
    env = dict(os.environ)
    env['DATABASE_PATH'] = str(output / 'isolated-default.db')
    env['PYTHONIOENCODING'] = 'utf-8'
    # Explicit build inputs override ignored .env.local files and shell settings.
    # Never bake a developer's producer key into a retained CI/build artifact.
    env['VITE_API_BASE_URL'] = 'http://localhost:8000/api'
    env['VITE_WS_BASE_URL'] = 'ws://localhost:8000'
    env['VITE_PRODUCER_API_KEY'] = ''
    return env


def run_checks(checks: list[tuple[str, list[str], Path]], output: Path, env: dict[str, str]) -> list[dict]:
    results = []
    for name, command, cwd in checks:
        print(f'Running {name}...', flush=True)
        started = time.monotonic()
        try:
            result = subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True,
                                    encoding='utf-8', errors='replace', check=False)
            code, log = result.returncode, result.stdout + result.stderr
        except OSError as exc:
            code, log = 127, str(exc)
        (output / f'{name}.log').write_text(log, encoding='utf-8')
        results.append({'name': name, 'command': command, 'cwd': str(cwd), 'exit_code': code,
                        'seconds': round(time.monotonic() - started, 2)})
        print(f'{name}: {"PASS" if code == 0 else "FAIL"} ({code})', flush=True)
        if code:
            print(log[-6000:], flush=True)
    return results


def source_identity() -> dict:
    def git(*args: str) -> bytes:
        return subprocess.check_output(['git', *args], cwd=ROOT)
    names = set(git('ls-files', '-z').decode().strip('\0').split('\0'))
    names.update(git('ls-files', '--others', '--exclude-standard', '-z').decode().strip('\0').split('\0'))
    files = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
             for name in sorted(names) if name and (ROOT / name).is_file()}
    return {'head': git('rev-parse', 'HEAD').decode().strip(),
            'git_status': git('status', '--porcelain=v1').decode(),
            'diff_sha256': hashlib.sha256(git('diff', '--binary', 'HEAD')).hexdigest(),
            'files_sha256': files}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='New evidence directory; existing directories are rejected')
    args = parser.parse_args()
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    output = (args.output or ROOT / '.quality' / stamp).resolve()
    output.mkdir(parents=True, exist_ok=False)
    identity = source_identity()
    env = check_environment(output)
    npm = shutil.which('npm.cmd' if sys.platform == 'win32' else 'npm') or 'npm'
    checks = [
        ('environment', [sys.executable, 'scripts/check_environment.py'], ROOT),
        ('pip-check', [sys.executable, '-m', 'pip', 'check'], ROOT),
        ('ruff', [sys.executable, '-m', 'ruff', 'check', 'backend', 'scripts', 'conftest.py'], ROOT),
        ('mypy', [sys.executable, '-m', 'mypy', 'backend/app', '--config-file', 'pyproject.toml',
                  '--cache-dir', str(output / 'mypy-cache')], ROOT),
        ('templates', [sys.executable, 'scripts/eventkit.py', 'validate'], ROOT),
        ('pytest', [sys.executable, '-m', 'pytest', 'backend/tests', '-q', '--basetemp',
                    str(output / 'pytest-tmp'), '--junitxml', str(output / 'pytest.xml')], ROOT),
        ('frontend-lint', [npm, 'run', 'lint'], ROOT / 'frontend'),
        ('frontend-build', [npm, 'run', 'build'], ROOT / 'frontend'),
    ]
    results = run_checks(checks, output, env)
    unchanged = source_identity() == identity
    success = all(result['exit_code'] == 0 for result in results) and unchanged
    report = {'started_at_utc': stamp, 'source': identity, 'results': results,
              'source_unchanged_during_checks': unchanged, 'passed': success}
    (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(f'Quality gate: {"PASS" if success else "FAIL"}. Evidence: {output}', flush=True)
    return 0 if success else 1


if __name__ == '__main__':
    raise SystemExit(main())
