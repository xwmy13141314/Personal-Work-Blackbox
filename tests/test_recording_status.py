# -*- coding: utf-8 -*-
"""录制状态口径测试：今日时长=墙钟跨度、有效活跃=active_seconds 合计、
启动时间=今日首次采集（来自 DB，跨重启不漂移）。
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from src.storage.database import Database
from src.ui.web_api import BlackboxAPI


class _StatusEngine:
    def __init__(self, db: Database, running: bool = True):
        self._db = db
        self._running = running
        self.is_privacy_mode = False


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "status.db")
    database.initialize()
    yield database
    database.close()


def _insert_session(db, start: datetime, end: datetime, active: float, idle: float = 0):
    with db._cursor() as cur:
        cur.execute(
            "INSERT INTO sessions (start_time, end_time, process_name, active_seconds, idle_seconds) "
            "VALUES (?, ?, ?, ?, ?)",
            (start.isoformat(), end.isoformat(), "test.exe", active, idle),
        )


def test_status_started_at_from_db_survives_restart(db):
    now = datetime.now().replace(microsecond=0)
    first = now - timedelta(hours=3)
    _insert_session(db, first, first + timedelta(minutes=50), active=1800, idle=120)
    _insert_session(db, now - timedelta(hours=1), now - timedelta(minutes=30),
                    active=1500, idle=300)

    api = BlackboxAPI(_StatusEngine(db, running=True))
    # 模拟 20:39 应用重启，进程内启动时间被覆盖
    restart_at = (now - timedelta(minutes=2)).isoformat()
    api._recording_started_at = restart_at

    st = api.get_status()
    assert st["started_at"] == first.isoformat()
    assert st["process_started_at"] == restart_at
    assert st["active_seconds"] == 3300
    assert st["elapsed_seconds"] == pytest.approx(10800, abs=5)
    assert st["recording_seconds"] == st["elapsed_seconds"]
    assert st["elapsed_seconds"] > st["active_seconds"]


def test_status_stopped_uses_last_session_end(db):
    now = datetime.now().replace(microsecond=0)
    first = now - timedelta(hours=5)
    last_end = now - timedelta(hours=1, minutes=30)
    _insert_session(db, first, first + timedelta(hours=1), active=2400)
    _insert_session(db, now - timedelta(hours=2), last_end, active=1800)

    api = BlackboxAPI(_StatusEngine(db, running=False))
    st = api.get_status()
    assert st["started_at"] == first.isoformat()
    assert st["active_seconds"] == 4200
    # 5h - 1.5h = 3.5h，不受「现在」影响
    assert st["elapsed_seconds"] == pytest.approx(12600, abs=1)


def test_status_no_sessions_falls_back_to_process_start(db):
    api = BlackboxAPI(_StatusEngine(db, running=True))
    started = datetime.now().replace(microsecond=0).isoformat()
    api._recording_started_at = started
    st = api.get_status()
    assert st["started_at"] == started
    assert st["elapsed_seconds"] == 0
    assert st["active_seconds"] == 0
    assert st["segment_count"] == 0
