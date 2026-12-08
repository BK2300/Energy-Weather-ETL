import sqlite3
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'code'))
import collect


def count(db, table):
    with sqlite3.connect(db) as conn:
        return conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]


def test_restart_and_catchup(tmp_path):
    db = collect.collect_once(tmp_path, 'demo', date(2026, 10, 25))
    assert count(db, 'collected_days') == 1
    assert count(db, 'energy_weather_hourly') == 48
    collect.collect_once(tmp_path, 'demo', date(2026, 10, 25))
    assert count(db, 'energy_weather_hourly') == 48
    collect.collect_once(tmp_path, 'demo', date(2026, 10, 27))
    assert count(db, 'collected_days') == 3
    assert count(db, 'energy_weather_hourly') == 146
    assert count(db, 'energy_15min') == 584
    assert not (tmp_path / 'live').exists()


def test_failed_day_is_retried(tmp_path, monkeypatch):
    original = collect.run
    db = collect.collect_once(tmp_path, 'demo', date(2026, 10, 25))
    def fail(*args):
        raise RuntimeError('source offline')
    monkeypatch.setattr(collect, 'run', fail)
    with pytest.raises(RuntimeError):
        collect.collect_once(tmp_path, 'demo', date(2026, 10, 26))
    assert count(db, 'collected_days') == 1
    monkeypatch.setattr(collect, 'run', original)
    collect.collect_once(tmp_path, 'demo', date(2026, 10, 26))
    assert count(db, 'collected_days') == 2
    assert count(db, 'energy_weather_hourly') == 98


def test_failed_first_day_is_not_skipped(tmp_path, monkeypatch):
    original = collect.run
    def fail(*args):
        raise RuntimeError('source offline')
    monkeypatch.setattr(collect, 'run', fail)
    with pytest.raises(RuntimeError):
        collect.collect_once(tmp_path, 'demo', date(2026, 10, 25))
    monkeypatch.setattr(collect, 'run', original)
    db = collect.collect_once(tmp_path, 'demo', date(2026, 10, 27))
    assert count(db, 'collected_days') == 3
    assert count(db, 'energy_weather_hourly') == 146
