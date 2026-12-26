"""Check the declared toolchain and installed pinned Python dependencies."""
from __future__ import annotations

import argparse
from importlib import metadata
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def check(runtime_only: bool = False) -> list[str]:
    versions = json.loads((ROOT / 'toolchain.json').read_text(encoding='utf-8'))
    errors: list[str] = []
    if platform.python_version() != versions['python']:
        errors.append(f"Python {versions['python']} required; found {platform.python_version()}")
    locks = ['requirements-runtime.txt'] + ([] if runtime_only else ['requirements-dev.txt'])
    for lock in locks:
        for line in (ROOT / 'backend' / lock).read_text(encoding='utf-8').splitlines():
            if not line.strip() or line.startswith(('#', '-r ')):
                continue
            name, expected = line.split('==', 1)
            try:
                installed = metadata.version(name)
            except metadata.PackageNotFoundError:
                installed = 'missing'
            if installed != expected:
                errors.append(f'{name}=={expected} required; found {installed}')
    if not runtime_only:
        for name in ['node', 'npm']:
            executable = shutil.which(name + '.cmd' if name == 'npm' and sys.platform == 'win32' else name)
            if not executable:
                errors.append(f'{name} is missing from PATH')
                continue
            result = subprocess.run([executable, '--version'], capture_output=True, text=True, check=False)
            actual = result.stdout.strip().lstrip('v')
            if result.returncode or actual != versions[name]:
                errors.append(f'{name} {versions[name]} required; found {actual or "unavailable"}')
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime', action='store_true', help='Check Python and player dependencies only')
    errors = check(parser.parse_args().runtime)
    for error in errors:
        print(error, file=sys.stderr)
    if not errors:
        print('Environment matches the declared toolchain and dependency locks.')
    return int(bool(errors))


if __name__ == '__main__':
    raise SystemExit(main())
