"""The quality runner must retain real command failures, including missing tools."""
import os
from pathlib import Path
import sys

from scripts.quality_gate import check_environment, run_checks


def test_quality_checks_keep_failures_and_continue_for_evidence(tmp_path: Path) -> None:
    results = run_checks([
        ('failure', [sys.executable, '-c', 'print("intentional failure"); raise SystemExit(7)'], tmp_path),
        ('missing', [str(tmp_path / 'missing-executable')], tmp_path),
        ('success', [sys.executable, '-c', 'print("still checked")'], tmp_path),
    ], tmp_path, dict(os.environ))
    assert [r['exit_code'] for r in results] == [7, 127, 0]
    assert 'intentional failure' in (tmp_path / 'failure.log').read_text()
    assert 'still checked' in (tmp_path / 'success.log').read_text()


def test_gate_does_not_embed_local_producer_key_or_use_player_database(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv('VITE_PRODUCER_API_KEY', 'synthetic-private-key')
    monkeypatch.setenv('DATABASE_PATH', 'player-save.db')
    env = check_environment(tmp_path)
    assert env['VITE_PRODUCER_API_KEY'] == ''
    assert env['DATABASE_PATH'] == str(tmp_path / 'isolated-default.db')
    assert os.environ['DATABASE_PATH'] == 'player-save.db'
