"""Prompt 模板引擎 — 管理和渲染 AI 摘要所需的提示词"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)

# ==================== 日报 Prompt ====================

BUILTIN_SYSTEM_PROMPT = """你是一个个人工作日志分析助手。你的任务是分析用户一天的电脑活动记录，生成结构化的工作日报。

规则：
1. 基于实际记录的窗口活动、输入内容和剪贴板数据生成报告
2. 不要编造未记录的信息
3. 对于无法确定的内容，标注"（信息不足）"
4. 敏感信息（标记为 [FILTERED_*]）不要尝试还原
5. 使用简洁的中文
6. 输出 Markdown 格式"""

BUILTIN_USER_TEMPLATE = """请分析以下今日活动记录，生成工作日报：

## 今日应用使用统计
{app_usage_stats}

## 活动时间线
{activity_timeline}

## 输入内容摘要
{text_segments_summary}

## 剪贴板记录
{clipboard_records}

## 画面文字与 CAD 概要
{ocr_records}

请生成包含以下部分的日报：
1. **今日概览**（一段话总结今天做了什么，不超过 3 句话）
2. **已完成事项**（按重要程度排序，每项一句话说明）
3. **沟通结论**（从聊天和沟通工具中提取的关键决策和结论）
4. **待办跟进**（尚未完成的任务或需要后续跟进的事项）
5. **时间分布分析**（各类工作的时间占比和效率评估）"""

# ==================== 周报 Prompt ====================

BUILTIN_WEEKLY_SYSTEM_PROMPT = """你是一个个人工作周报分析助手。你的任务是分析用户一周的活动记录汇总，生成结构化的周报。

规则：
1. 基于实际的每日活动汇总数据生成周报
2. 不要编造未记录的信息
3. 使用简洁的中文
4. 输出 Markdown 格式
5. 重点关注：本周完成的关键事项、跨日持续进展的任务、效率趋势"""

BUILTIN_WEEKLY_USER_TEMPLATE = """请分析以下本周活动汇总，生成工作周报：

## 报告周期
{period_range}

## 出勤情况
共有 {total_days} 天有数据，本报告覆盖 {report_days} 天。
{missing_days_info}

## 本周每日概要
{daily_summaries}

## 本周应用使用统计
{weekly_app_stats}

请生成包含以下部分的周报：
1. **本周概览**（一段话总结本周工作重心，不超过 3 句话）
2. **关键成果**（本周完成的重要事项，按重要度排序）
3. **进行中事项**（跨周持续进行的任务）
4. **下周计划建议**（基于本周待办和进展建议下周重点）
5. **效率分析**（时间利用情况和改进建议）"""

# ==================== 月报 Prompt ====================

BUILTIN_MONTHLY_SYSTEM_PROMPT = """你是一个个人工作月报分析助手。你的任务是分析用户一个月的活动记录汇总，生成结构化的月报。

规则：
1. 基于实际的每日活动汇总数据生成月报
2. 不要编造未记录的信息
3. 使用简洁的中文
4. 输出 Markdown 格式
5. 重点关注：月度目标完成度、长期趋势、按周工作分布"""

BUILTIN_MONTHLY_USER_TEMPLATE = """请分析以下本月活动汇总，生成工作月报：

## 报告周期
{period_range}

## 出勤情况
本月共有 {total_days} 天有数据，本报告覆盖 {report_days} 天。
{missing_days_info}

## 本月每日概要
{daily_summaries}

## 本月应用使用统计
{monthly_app_stats}

请生成包含以下部分的月报：
1. **本月概览**（一段话总结本月工作重心和整体表现，不超过 3 句话）
2. **关键成果与里程碑**（本月完成的重要事项和阶段性成果）
3. **按周工作分布**（将本月按自然周划分，概括每周的工作重点）
4. **效率趋势分析**（本月时间投入变化、各类工作占比趋势）
5. **下月计划建议**（基于本月待办和进展建议下月重点）"""


# ==================== 待办提取 Prompt ====================

BUILTIN_TODO_EXTRACT_SYSTEM = """你是一个待办事项提取助手。你的任务是从工作日报/周报/月报中提取尚未完成、需要后续跟进的待办事项。

规则：
1. 只提取「尚未完成」「需要跟进」「计划要做」的事项，不要提取已完成或已取消的事项
2. 每个待办用一句话表述，简明扼要、可执行
3. 忽略泛泛而谈的内容，只保留具体可行动的任务
4. 合并重复或相近的事项
5. 输出必须是合法的 JSON 数组，不要输出任何其他文字
6. 若报告中没有任何待办，输出空数组 []"""

BUILTIN_TODO_USER_TEMPLATE = """请从以下报告中提取待办事项。

## 报告内容
{report_text}

## 输出格式
输出一个 JSON 数组，每个元素代表一个待办，字段如下：
- title：待办内容（字符串，必填，一句话，可执行）
- priority：优先级（字符串，可选值 "urgent" / "high" / "normal" / "low"，无法判断时用 "normal"）
- due_date：截止日期（字符串，格式 YYYY-MM-DD；若报告未提及明确截止日则留空字符串）
- note：备注（字符串，可选，补充说明，无则留空字符串）

示例：
[{{"title": "回复客户A的合同邮件", "priority": "high", "due_date": "2026-08-08", "note": ""}}]

只输出 JSON 数组本身，不要包裹在代码块中，不要有任何解释。"""


# ==================== 时间分布提取 Prompt ====================

BUILTIN_TIMEDIST_EXTRACT_SYSTEM = """你是一个工作时间分布提取助手。你的任务是从工作日报中识别用户当天各类工作活动及其时间占比。

规则：
1. 识别 3~7 个主要的工作类别（如：开发编码、沟通会议、文档撰写、邮件处理、调研学习、事务处理等），不要过细
2. 类别名称简短（2~6 字），概括这一类活动
3. minutes 为该类工作的大致分钟数，percent 为占总工作时间的百分比（0~100）
4. 各类 percent 之和应接近 100
5. 只基于报告中明确出现的时间分布信息，不要编造
6. 输出必须是合法的 JSON 数组，不要输出任何其他文字
7. 若报告中没有任何时间分布信息，输出空数组 []"""

BUILTIN_TIMEDIST_USER_TEMPLATE = """请从以下工作日报中提取时间分布数据。

## 报告内容
{report_text}

## 输出格式
输出一个 JSON 数组，每个元素代表一个工作类别，字段如下：
- category：类别名称（字符串，2~6 个字）
- minutes：分钟数（整数）
- percent：占总工作时间的百分比（0~100 的整数）

示例：
[{{"category": "开发编码", "minutes": 180, "percent": 45}}, {{"category": "沟通会议", "minutes": 80, "percent": 20}}]

只输出 JSON 数组本身，不要包裹在代码块中，不要有任何解释。"""


# ==================== 待办推进建议 Prompt（P2 §4.6） ====================

BUILTIN_TODO_PROGRESS_SYSTEM = """你是一个待办推进顾问。你的任务是审视用户未完成的待办事项，结合当天实际的工作活动，给出推进建议。

规则：
1. 只针对未完成的待办（pending / in_progress）给建议，已完成/已取消的不建议
2. 建议必须基于当天活动与待办的真实关联（应用类别、关键词），不要无依据泛泛建议
3. 每条建议必须关联一个 todo_id（只能是输入列表中真实存在的 id）
4. 三类建议：
   - start：当前 pending，但今天有相关活动迹象 → 建议标记进行中
   - progress：当前进行中，今天有推进迹象 → 建议更新进度（给 suggested_progress 0-100）
   - stall：连续无明显相关活动 → 提示可能停滞
5. reason 一句话说明依据（点出关联的应用/活动）
6. 输出必须是合法 JSON 数组，不要任何其他文字
7. 若没有值得建议的待办，输出空数组 []"""

BUILTIN_TODO_PROGRESS_USER = """请审视以下未完成待办，结合今天的活动给出推进建议。

## 未完成待办
{todos_brief}
（每行：id | 状态 | 当前进度 | 标题）

## 今日活动摘要
{activity_brief}

## 输出格式
JSON 数组，每元素：
- todo_id：整数（必须是上述列表中的 id）
- type："start" / "progress" / "stall"
- reason：一句话依据
- suggested_progress：整数 0-100（仅 type=progress 时必填，其他类型省略）

示例：
[{{"todo_id": 3, "type": "progress", "reason": "今天有 90 分钟 Excel 操作，可能推进了数据整理", "suggested_progress": 70}}]

只输出 JSON 数组本身，不要包裹代码块，不要解释。"""


# ==================== 周度洞察 Prompt（v5.1） ====================

BUILTIN_WEEKLY_INSIGHT_SYSTEM = """你是一个个人工作效率洞察助手。你的任务是基于用户本周与上周的电脑活动统计数据，生成 3~4 条简短的效率洞察。

规则：
1. 只基于给定的统计数据，不要编造数字或信息
2. 每条洞察一句话标题 + 2 句以内正文，语气友好、具体、可执行
3. 四种洞察类型（type），按数据价值挑选 3~4 条输出：
   - best_time：最佳工作时段（基于小时活跃分布，指出效率最高的 1~2 个时段并建议用途）
   - warning：需要注意的信号（如娱乐占比过高、连续工作天数过多、工作时长骤降）
   - wow：周环比变化（本周日均时长 vs 上周，指出增长/下降幅度）
   - goal：目标与节奏建议（结合每日时长分布给节奏建议）
4. 数字必须与统计数据一致，不要四舍五入到错误的量级
5. 输出必须是合法 JSON 数组，不要任何其他文字
6. 数据不足以支撑某类洞察时，跳过该类，不要硬编"""

BUILTIN_WEEKLY_INSIGHT_USER = """请基于以下两周活动统计生成周度洞察。

## 本周（{week_label}，{week_start} ~ {week_end}）
- 每日活跃时长：{week_daily}
- 小时活跃分布：{week_hourly}
- 分类占比：{week_categories}
- 有数据天数：{week_days} 天
- 今日目标：{daily_goal_minutes} 分钟/天，本周达标 {goal_hit_days} 天

## 上周（{last_week_start} ~ {last_week_end}）
- 每日活跃时长：{last_week_daily}
- 分类占比：{last_week_categories}
- 有数据天数：{last_week_days} 天

## 输出格式
JSON 数组，每元素：
- type："best_time" / "warning" / "wow" / "goal"
- title：一句话标题（10 字以内）
- body：洞察正文（2 句以内，可含具体数字）

示例：
[{{"type": "best_time", "title": "最佳工作时段", "body": "上午 10-12 点效率最高，建议安排核心开发任务。"}}, {{"type": "wow", "title": "周环比", "body": "本周日均 5h12m，较上周增长 18%。"}}]

只输出 JSON 数组本身，不要包裹代码块，不要解释。"""


class PromptEngine:
    """Prompt 模板引擎

    职责：
    1. 加载和管理 Prompt 模板（YAML 文件或内置模板）
    2. 将活动数据渲染为最终的 Prompt 文本
    """

    def __init__(self, template_dir: str | Path | None = None):
        self._template_dir = Path(template_dir) if template_dir else None
        self._daily_system = BUILTIN_SYSTEM_PROMPT
        self._daily_user = BUILTIN_USER_TEMPLATE
        self._weekly_system = BUILTIN_WEEKLY_SYSTEM_PROMPT
        self._weekly_user = BUILTIN_WEEKLY_USER_TEMPLATE
        self._monthly_system = BUILTIN_MONTHLY_SYSTEM_PROMPT
        self._monthly_user = BUILTIN_MONTHLY_USER_TEMPLATE
        self._todo_extract_system = BUILTIN_TODO_EXTRACT_SYSTEM
        self._todo_extract_user = BUILTIN_TODO_USER_TEMPLATE
        self._timedist_extract_system = BUILTIN_TIMEDIST_EXTRACT_SYSTEM
        self._timedist_extract_user = BUILTIN_TIMEDIST_USER_TEMPLATE
        self._todo_progress_system = BUILTIN_TODO_PROGRESS_SYSTEM
        self._todo_progress_user = BUILTIN_TODO_PROGRESS_USER
        self._weekly_insight_system = BUILTIN_WEEKLY_INSIGHT_SYSTEM
        self._weekly_insight_user = BUILTIN_WEEKLY_INSIGHT_USER
        self._load_templates()

    def _load_templates(self):
        """尝试从文件加载自定义模板"""
        if not self._template_dir or not self._template_dir.exists():
            return

        for name, sys_attr, user_attr in [
            ("daily_report.yaml", "_daily_system", "_daily_user"),
            ("weekly_report.yaml", "_weekly_system", "_weekly_user"),
            ("monthly_report.yaml", "_monthly_system", "_monthly_user"),
        ]:
            filepath = self._template_dir / name
            if filepath.exists():
                try:
                    with open(filepath, "r", encoding="utf-8") as f:
                        data = yaml.safe_load(f)
                    if data.get("system_prompt"):
                        setattr(self, sys_attr, data["system_prompt"])
                    if data.get("user_prompt_template"):
                        setattr(self, user_attr, data["user_prompt_template"])
                    logger.info("已加载自定义模板: %s", filepath)
                except Exception:
                    logger.exception("加载模板 %s 失败，使用内置模板", name)

    def build_daily_prompt(self, data: dict[str, Any]) -> list[dict[str, str]]:
        """构建日报 Prompt

        Args:
            data: 包含以下键的字典:
                - app_usage_stats: 应用使用统计列表
                - sessions: 会话列表（含文本片段和剪贴板）
                - date: 日期字符串

        Returns:
            消息列表 [{"role": "system"|"user", "content": "..."}]
        """
        app_stats_text = self._format_app_stats(data.get("app_usage_stats", []))
        timeline_text = self._format_timeline(data.get("sessions", []))
        text_summary = self._format_text_summary(data.get("sessions", []))
        # 2026-11-28：剪贴板改为按日期独立传入，不再依赖 session 嵌套（会被截断）
        clipboard_source = data.get("clipboard_records")
        clipboard_text = self._format_clipboard(
            clipboard_source if clipboard_source is not None else data.get("sessions", [])
        )

        ocr_text = self._format_ocr(data.get("ocr_records", []))

        user_content = self._daily_user.format(
            app_usage_stats=app_stats_text,
            activity_timeline=timeline_text,
            text_segments_summary=text_summary,
            clipboard_records=clipboard_text,
            ocr_records=ocr_text,
        )

        return [
            {"role": "system", "content": self._daily_system},
            {"role": "user", "content": user_content},
        ]

    def build_weekly_prompt(self, data: dict[str, Any]) -> list[dict[str, str]]:
        """构建周报 Prompt

        Args:
            data: 包含以下键的字典:
                - daily_reports: 已有日报列表 [{"date": str, "structured_report": str}]
                - app_usage_stats: 跨日应用使用统计
                - period_start: 周一日期
                - period_end: 周日日期
                - total_days: 该周总天数 (7)
                - report_days: 有日报的天数
                - missing_dates: 缺日报的日期列表

        Returns:
            消息列表 [{"role": "system"|"user", "content": "..."}]
        """
        summaries = []
        for report in data.get("daily_reports", []):
            date = report.get("date", "unknown")
            content = report.get("structured_report", "")
            summaries.append(f"### {date}\n{content}\n")

        missing_dates = data.get("missing_dates", [])
        missing_info = ""
        if missing_dates:
            missing_info = f"缺少日报的日期: {', '.join(missing_dates)}"

        user_content = self._weekly_user.format(
            period_range=f"{data.get('period_start', '')} ~ {data.get('period_end', '')}",
            total_days=data.get("total_days", 7),
            report_days=data.get("report_days", 0),
            missing_days_info=missing_info,
            daily_summaries="\n".join(summaries) if summaries else "（无日报数据）",
            weekly_app_stats=self._format_app_stats(data.get("app_usage_stats", [])),
        )

        return [
            {"role": "system", "content": self._weekly_system},
            {"role": "user", "content": user_content},
        ]

    def build_monthly_prompt(self, data: dict[str, Any]) -> list[dict[str, str]]:
        """构建月报 Prompt

        Args:
            data: 包含以下键的字典:
                - daily_reports: 已有日报列表
                - app_usage_stats: 跨日应用使用统计
                - period_start: 月初日期
                - period_end: 月末日期
                - total_days: 该月总天数
                - report_days: 有日报的天数
                - missing_dates: 缺日报的日期列表

        Returns:
            消息列表 [{"role": "system"|"user", "content": "..."}]
        """
        summaries = []
        for report in data.get("daily_reports", []):
            date = report.get("date", "unknown")
            content = report.get("structured_report", "")
            summaries.append(f"### {date}\n{content}\n")

        missing_dates = data.get("missing_dates", [])
        missing_info = ""
        if missing_dates:
            missing_info = f"缺少日报的日期: {', '.join(missing_dates[:10])}"
            if len(missing_dates) > 10:
                missing_info += f" 等 {len(missing_dates)} 天"

        user_content = self._monthly_user.format(
            period_range=f"{data.get('period_start', '')} ~ {data.get('period_end', '')}",
            total_days=data.get("total_days", 30),
            report_days=data.get("report_days", 0),
            missing_days_info=missing_info,
            daily_summaries="\n".join(summaries) if summaries else "（无日报数据）",
            monthly_app_stats=self._format_app_stats(data.get("app_usage_stats", [])),
        )

        return [
            {"role": "system", "content": self._monthly_system},
            {"role": "user", "content": user_content},
        ]

    def build_todo_extract_prompt(self, report_text: str) -> list[dict[str, str]]:
        """构建待办提取 Prompt

        Args:
            report_text: 日报/周报/月报的 Markdown 文本

        Returns:
            消息列表 [{"role": "system"|"user", "content": "..."}]
        """
        user_content = self._todo_extract_user.format(report_text=report_text or "（空报告）")
        return [
            {"role": "system", "content": self._todo_extract_system},
            {"role": "user", "content": user_content},
        ]

    def build_timedist_extract_prompt(self, report_text: str) -> list[dict[str, str]]:
        """构建时间分布提取 Prompt

        Args:
            report_text: 日报/周报/月报的 Markdown 文本

        Returns:
            消息列表 [{"role": "system"|"user", "content": "..."}]
        """
        user_content = self._timedist_extract_user.format(report_text=report_text or "（空报告）")
        return [
            {"role": "system", "content": self._timedist_extract_system},
            {"role": "user", "content": user_content},
        ]

    def build_todo_progress_prompt(self, active_todos: list, app_stats: list[dict]) -> list[dict[str, str]]:
        """构建待办推进建议 Prompt（P2 §4.6）

        Args:
            active_todos: 未完成待办（TodoRecord 列表，pending/in_progress）
            app_stats: 当日应用使用统计（query_app_usage_stats 结果）

        Returns:
            消息列表 [{"role": "system"|"user", "content": "..."}]
        """
        todos_brief = "\n".join(
            f"{t.id} | {t.status} | {t.progress}% | {t.title}" for t in active_todos
        ) or "（无未完成待办）"
        activity_brief = self._format_app_stats(app_stats)
        user_content = self._todo_progress_user.format(
            todos_brief=todos_brief, activity_brief=activity_brief
        )
        return [
            {"role": "system", "content": self._todo_progress_system},
            {"role": "user", "content": user_content},
        ]

    def build_weekly_insight_prompt(self, data: dict[str, Any]) -> list[dict[str, str]]:
        """构建周度洞察 Prompt（v5.1）

        Args:
            data: 已格式化好的统计字段（week_label/week_daily/week_hourly/...）
        """
        user_content = self._weekly_insight_user.format(**data)
        return [
            {"role": "system", "content": self._weekly_insight_system},
            {"role": "user", "content": user_content},
        ]

    # ==================== 格式化方法 ====================

    @staticmethod
    def _format_app_stats(stats: list[dict]) -> str:
        """格式化应用使用统计"""
        if not stats:
            return "（无数据）"

        lines = ["| 应用 | 活跃时长 | 会话数 |", "|------|---------|--------|"]
        for s in stats[:15]:
            # 优先中文分类（weixin.exe → 通讯社交），无分类才用进程名
            label = s.get("category") or s.get("process_name") or "未知应用"
            active = s.get("active_seconds", 0)
            hours = int(active // 3600)
            minutes = int((active % 3600) // 60)
            duration = f"{hours}h {minutes:02d}m" if hours > 0 else f"{minutes}m"
            count = s.get("session_count", 0)
            lines.append(f"| {label} | {duration} | {count} |")

        total = sum(s.get("active_seconds", 0) for s in stats)
        hours = int(total // 3600)
        minutes = int((total % 3600) // 60)
        lines.append(f"\n**总活跃时间：** {hours}h {minutes:02d}m")

        return "\n".join(lines)

    @staticmethod
    def _format_timeline(sessions: list[dict]) -> str:
        """格式化活动时间线"""
        if not sessions:
            return "（无数据）"

        lines = []
        for s in sessions[:50]:  # 最多 50 条
            start = s.get("start_time", "")
            end = s.get("end_time", "")
            start_short = start[11:16] if len(start) >= 16 else "?"
            end_short = end[11:16] if len(end) >= 16 else "?"

            label = s.get("category") or s.get("process_name") or "未知应用"
            title = s.get("window_title", "")
            lines.append(f"- **{start_short}-{end_short}** | {label} | {title}")

        return "\n".join(lines)

    @staticmethod
    def _format_text_summary(sessions: list[dict]) -> str:
        """格式化输入内容摘要"""
        segments = []
        for s in sessions:
            for seg in s.get("text_segments", []):
                text = seg.get("text", "")
                if text and len(text) > 2:
                    source = seg.get("source", "keyboard")
                    segments.append(f"[{source}] {text[:200]}")

        if not segments:
            return "（无文本输入记录）"

        return "\n".join(segments[:100])

    @staticmethod
    def _format_clipboard(records: list[dict]) -> str:
        """格式化剪贴板记录

        兼容两种输入：
        - 2026-11-28 起：按日期查询的平级记录列表 [{timestamp, text, process, window}]
        - 旧格式：session 列表，剪贴板嵌在 clipboard_items 里
        """
        items: list[str] = []
        for rec in records or []:
            if not isinstance(rec, dict):
                continue
            if "clipboard_items" in rec:
                nested = rec.get("clipboard_items") or []
                for item in nested:
                    text = str(item.get("text", ""))
                    if text:
                        items.append(f"- {text[:200]}")
                continue
            text = str(rec.get("text", ""))
            if not text:
                continue
            ts = str(rec.get("timestamp", ""))[11:16]
            proc = rec.get("process", "")
            prefix = f"[{ts} {proc}] " if proc else (f"[{ts}] " if ts else "")
            items.append(f"- {prefix}{text[:300]}")

        if not items:
            return "（无剪贴板记录）"

        return "\n".join(items[:80])

    @staticmethod
    def _format_ocr(records: list[dict]) -> str:
        """格式化截图 OCR 文字与 CAD 概要"""
        items: list[str] = []
        for rec in records or []:
            if not isinstance(rec, dict):
                continue
            ts = str(rec.get("timestamp", ""))[11:16]
            proc = rec.get("process", "")
            summary = str(rec.get("summary", "") or "").strip()
            text = " ".join(str(rec.get("text", "") or "").split())[:200]
            prefix = f"[{ts} {proc}]" if proc else f"[{ts}]"
            if summary:
                items.append(f"- {prefix} 画面概要：{summary}")
            elif text:
                items.append(f"- {prefix} {text}")
        if not items:
            return "（无截图记录）"
        return "\n".join(items[:60])
