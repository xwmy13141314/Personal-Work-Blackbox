"""Markdown 日志导出器"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from src.processor.session_merge import merge_adjacent_sessions, source_ids

if TYPE_CHECKING:
    from .database import Database

logger = logging.getLogger(__name__)


def _format_duration(seconds: float) -> str:
    """将秒数格式化为 Xh Ym 格式"""
    if seconds < 60:
        return f"{int(seconds)}s"
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    if hours > 0:
        return f"{hours}h {minutes:02d}m"
    return f"{minutes}m"


class MarkdownExporter:
    """每日 Markdown 日志导出器"""

    def __init__(self, db: Database, export_dir: str | Path):
        self._db = db
        self._export_dir = Path(export_dir)

    def export_daily(self, date: str | None = None) -> Path:
        """导出指定日期的日志为 Markdown 文件

        Args:
            date: 日期字符串 YYYY-MM-DD，默认为今天

        Returns:
            导出的文件路径
        """
        target_date = date or datetime.now().strftime("%Y-%m-%d")
        self._export_dir.mkdir(parents=True, exist_ok=True)

        # 查询数据
        sessions = self._db.query_sessions(date=target_date, limit=3000)
        app_stats = self._db.query_category_stats(date=target_date)
        query_clipboard = getattr(self._db, "query_clipboard_records_by_date", None)
        clipboard = query_clipboard(target_date) if callable(query_clipboard) else []
        if not isinstance(clipboard, list):
            clipboard = []
        query_ocr = getattr(self._db, "query_ocr_records_by_date", None)
        ocr = query_ocr(target_date) if callable(query_ocr) else []
        if not isinstance(ocr, list):
            ocr = []

        # 合并碎片会话（只读展示层，不改数据库）
        try:
            from src.config.settings import Settings
            gap = Settings.get_instance().get("collection.session_merge_gap_seconds", 10)
        except Exception:
            gap = 10
        sessions = merge_adjacent_sessions(sessions, gap)

        if not sessions and not clipboard and not ocr:
            logger.info("日期 %s 无数据，跳过导出", target_date)
            return self._export_dir / f"{target_date}.md"

        # 生成 Markdown
        md = self._build_markdown(target_date, sessions, app_stats, clipboard, ocr)

        # 写入文件
        output_path = self._export_dir / f"{target_date}.md"
        output_path.write_text(md, encoding="utf-8")
        logger.info("日志已导出: %s", output_path)
        return output_path

    def _build_markdown(
        self, date: str, sessions: list, app_stats: list,
        clipboard: list[dict] | None = None, ocr: list[dict] | None = None,
    ) -> str:
        """构建 Markdown 内容"""
        lines: list[str] = []

        # 标题
        dt = datetime.strptime(date, "%Y-%m-%d")
        weekday_names = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
        weekday = weekday_names[dt.weekday()]
        lines.append(f"# 工作日志 - {date}（{weekday}）\n")

        # 今日概览
        lines.append("## 今日概览\n")
        total_active = sum(s["active_seconds"] for s in app_stats)
        total_idle = sum(s["idle_seconds"] for s in app_stats)

        lines.append("| 应用 | 活跃时长 | 会话数 |")
        lines.append("|------|---------|--------|")
        for stat in app_stats[:10]:  # 只显示前 10 个
            label = stat.get("category") or stat.get("process_name") or "未知应用"
            duration = _format_duration(stat["active_seconds"])
            count = stat["session_count"]
            lines.append(f"| {label} | {duration} | {count} |")

        lines.append(f"\n**总活跃时间：** {_format_duration(total_active)}  ")
        lines.append(f"**空闲/休息：** {_format_duration(total_idle)}\n")
        lines.append("---\n")

        # 活动时间线
        lines.append("## 活动时间线\n")

        for session in sessions:
            start = session.start_time
            if isinstance(start, str) and len(start) >= 16:
                start_short = start[11:16]
            else:
                start_short = "?"

            end = session.end_time
            if isinstance(end, str) and len(end) >= 16:
                end_short = end[11:16]
            else:
                end_short = "?"

            label = getattr(session, "category", None) or session.process_name or "未知应用"
            title = session.window_title or ""
            duration = _format_duration(session.active_seconds)

            lines.append(f"### {start_short} - {end_short} | {label} | {duration}")
            if title:
                lines.append(f"**{title}**\n")

            # 文本片段（含被合并进来的原始会话）
            segments: list = []
            for sid in source_ids(session):
                segments.extend(self._db.query_text_segments(sid))
            segments.sort(key=lambda s: s.timestamp or "")
            for seg in segments:
                if seg.source == "clipboard":
                    lines.append(f"> [剪贴板] {seg.raw_text[:200]}")
                else:
                    lines.append(f"> {seg.raw_text[:200]}")

            lines.append("")

        # 剪贴板全文（2026-11-28 新增：中文全文最可靠的来源）
        if clipboard:
            lines.append("---\n")
            lines.append(f"## 剪贴板全文（{len(clipboard)} 条）\n")
            for item in clipboard:
                ts = str(item.get("timestamp", ""))[11:16]
                proc = item.get("process", "")
                text = str(item.get("text", "")).replace("\n", " ")
                prefix = f"[{ts} {proc}]" if proc else f"[{ts}]"
                lines.append(f"> {prefix} {text[:500]}")
            lines.append("")

        # 画面文字 / CAD 概要（2026-11-28 新增）
        if ocr:
            lines.append("---\n")
            lines.append(f"## 画面文字与 CAD 概要（{len(ocr)} 张）\n")
            for item in ocr:
                ts = str(item.get("timestamp", ""))[11:16]
                proc = item.get("process", "")
                summary = str(item.get("summary", "") or "").strip()
                text = " ".join(str(item.get("text", "") or "").split())[:400]
                image = str(item.get("image", "") or "")
                prefix = f"[{ts} {proc}]" if proc else f"[{ts}]"
                if summary:
                    lines.append(f"> {prefix} **概要**：{summary}")
                if text:
                    lines.append(f"> {prefix} 画面文字：{text}")
                if image:
                    lines.append(f"> 截图：`{image}`")
            lines.append("")

        return "\n".join(lines)
