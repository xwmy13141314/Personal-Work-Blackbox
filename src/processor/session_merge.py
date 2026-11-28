"""相邻碎片会话合并（展示层）

采集时保留原始会话粒度，导出日报/工作日志时把「同一应用、间隔很短」的
连续会话并成一条逻辑会话，避免微信一天 153 段、钉钉 94 段把时间线淹没。

合并发生在展示层，不改动数据库里的原始记录；合并后的会话对象上会挂
``_source_ids``，列出被合并进来的原始会话 id，供文本片段查询使用。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any


def _parse_dt(value: Any) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            pass
    return None


def merge_adjacent_sessions(sessions: list, gap_seconds: int = 10) -> list:
    """合并同一应用、前后间隔不超过 gap_seconds 的会话

    Args:
        sessions: 按 start_time 倒序排列的 SessionRecord 列表
        gap_seconds: 合并阈值（秒），<=0 表示不合并

    Returns:
        合并后的列表（元素仍是原 SessionRecord 实例，附加 _source_ids）
    """
    if gap_seconds <= 0 or not sessions:
        return sessions

    merged: list = []
    for session in sessions:
        ids = list(getattr(session, "_source_ids", None) or [session.id])

        if merged:
            prev = merged[-1]
            same_process = (prev.process_name or "").lower() == (session.process_name or "").lower()
            if same_process:
                prev_start = _parse_dt(prev.start_time)
                cur_end = _parse_dt(session.end_time)
                if prev_start and cur_end:
                    gap = (prev_start - cur_end).total_seconds()
                    if 0 <= gap <= gap_seconds:
                        # session 更早，prev 更新 → 合并进 prev
                        prev.start_time = session.start_time
                        prev.active_seconds = (prev.active_seconds or 0) + (session.active_seconds or 0)
                        prev.idle_seconds = (prev.idle_seconds or 0) + (session.idle_seconds or 0)
                        if not prev.window_title and session.window_title:
                            prev.window_title = session.window_title
                        prev._source_ids = ids + list(
                            getattr(prev, "_source_ids", None) or [prev.id]
                        )
                        continue

        session._source_ids = ids
        merged.append(session)

    return merged


def source_ids(session) -> list[int]:
    """取会话对应的所有原始 id"""
    return list(getattr(session, "_source_ids", None) or [session.id])
