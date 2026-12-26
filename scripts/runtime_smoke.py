"""Prove the runtime-only install serves and completes a disposable season."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    for module in ['pytest', 'httpx', 'mypy', 'ruff', 'openai']:
        if importlib.util.find_spec(module) is not None:
            raise RuntimeError(f'Runtime-only smoke requires a clean environment without {module}')
    subprocess.run([sys.executable, 'scripts/check_environment.py', '--runtime'], cwd=ROOT, check=True)
    subprocess.run([sys.executable, 'scripts/eventkit.py', 'validate'], cwd=ROOT, check=True)
    with tempfile.TemporaryDirectory(prefix='bb-sim-runtime-') as temporary:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        env = dict(os.environ)
        env['DATABASE_PATH'] = str(Path(temporary) / 'smoke.db')
        env['PRODUCER_API_KEY'] = 'disposable-runtime-smoke'
        env['PYTHONIOENCODING'] = 'utf-8'
        with (Path(temporary) / 'server.log').open('w', encoding='utf-8') as log:
            process = subprocess.Popen(
                [sys.executable, '-m', 'uvicorn', 'backend.app.main:app', '--host', '127.0.0.1',
                 '--port', str(port)], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0)
            try:
                def request(path: str, payload: dict | None = None) -> dict:
                    body = json.dumps(payload).encode() if payload is not None else None
                    req = Request(f'http://127.0.0.1:{port}{path}', data=body,
                                  headers={'Content-Type': 'application/json',
                                           'X-Producer-Key': 'disposable-runtime-smoke'})
                    with urlopen(req, timeout=60) as response:
                        return json.load(response)

                deadline = time.monotonic() + 30
                while True:
                    try:
                        request('/health')
                        break
                    except URLError:
                        if process.poll() is not None or time.monotonic() >= deadline:
                            raise RuntimeError('Runtime server did not become healthy')
                        time.sleep(0.1)
                season = request('/api/seasons', {'name': 'Runtime smoke', 'houseguest_count': 12,
                                                  'config': {'seed': 20260906}})
                season_id = season['season']['id']
                result = request(f'/api/seasons/{season_id}/run-full', {})
                if result['state']['season']['status'] != 'complete' or not result['finale'].get('winner_id'):
                    raise RuntimeError('Runtime-only season did not complete with a winner')
                print(json.dumps({'runtime_smoke': 'PASS', 'season_id': season_id,
                                  'winner_id': result['finale']['winner_id'],
                                  'week': result['state']['season']['current_week']}))
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=10)


if __name__ == '__main__':
    main()
