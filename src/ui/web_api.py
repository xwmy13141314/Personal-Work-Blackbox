"""pywebview JS 桥接 API 适配层

把 BlackboxEngine 包装成 JSON-able 输入输出的扁平方法，
供前端经 window.pywebview.api.* 调用。

约束（pywebview 限制）：返回值必须是 dict/list/str/int/float/bool/None，
严禁返回 dataclass 实例或 Path 对象。
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

_APP_VERSION = "5.5.5"


class BlackboxAPI:
    """JS 桥接 API：持有 engine，对外暴露扁平方法"""

    def __init__(self, engine):
        self._engine = engine
        # 异步任务表：task_id -> {status, result, error}
        self._tasks: dict[str, dict] = {}
        self._lock = threading.Lock()
        self._task_seq = 0
        # engine.pause/resume 无状态查询，API 层自行维护
        self._is_paused = False
        self._recording_started_at: str | None = None
        # pywebview 窗口引用（由 web_ui 在创建窗口后注入，用于文件保存对话框等）
        self._window = None

    def bind_window(self, window) -> None:
        """注入 pywebview 窗口引用（create_file_dialog 等需要）"""
        self._window = window

    # ==================== 生命周期 ====================

    def ping(self) -> dict:
        """前端 pywebviewready 后首调，确认桥接就绪"""
        return {"ready": True, "version": _APP_VERSION}

    def get_status(self) -> dict:
        """采集状态快照

        时长口径（v5.5.5 起明确区分）：
        - elapsed_seconds / recording_seconds：今日墙钟录制跨度
          （今日首条会话起点 → 当前或末条终点），跨应用重启不重置；
        - active_seconds：今日有效活跃时长（扣除空闲与采集中断），
          用于驾驶舱/统计视图；
        - started_at：今日首次采集时间（来自 DB），started 后即使重启也不漂移；
        - process_started_at：本次进程启动时间，仅作悬浮提示。
        """
        engine = self._engine
        today = datetime.now().strftime("%Y-%m-%d")
        active_seconds = 0.0
        elapsed_seconds = 0.0
        segment_count = 0
        first_started_at: str | None = None
        try:
            if engine._db.is_connected:
                # 今日累计活跃时长（聚合各应用 active_seconds）
                stats = engine._db.query_app_usage_stats(today)
                active_seconds = sum(s.get("active_seconds", 0) for s in stats)
                # 今日文本片段数
                segment_count = len(engine._db.query_all_text_for_date(today))
                # 今日墙钟跨度 + 首次采集时间（跨重启稳定）
                first_started_at, last_end = engine._db.query_today_session_bounds(today)
                if first_started_at:
                    start_dt = datetime.fromisoformat(first_started_at)
                    if engine._running:
                        end_dt = datetime.now()
                    elif last_end:
                        end_dt = datetime.fromisoformat(last_end)
                    else:
                        end_dt = start_dt
                    elapsed_seconds = max(0.0, (end_dt - start_dt).total_seconds())
        except Exception:
            logger.exception("读取状态失败")
        if first_started_at is None:
            first_started_at = self._recording_started_at
        return {
            "is_running": engine._running,
            "is_paused": self._is_paused,
            "is_privacy": engine.is_privacy_mode,
            "started_at": first_started_at,
            "process_started_at": self._recording_started_at,
            "recording_seconds": round(elapsed_seconds, 1),
            "active_seconds": round(active_seconds, 1),
            "elapsed_seconds": round(elapsed_seconds, 1),
            "segment_count": segment_count,
            "today": today,
        }

    # ==================== 录制控制（同步） ====================

    def start_recording(self) -> dict:
        try:
            engine = self._engine
            engine.start()
            self._is_paused = False
            self._recording_started_at = datetime.now().isoformat()
            return {"ok": True, "started_at": self._recording_started_at}
        except Exception as e:
            logger.exception("启动录制失败")
            return {"ok": False, "error": str(e)}

    def stop_recording(self) -> dict:
        try:
            self._engine.stop()
            self._is_paused = False
            self._recording_started_at = None
            return {"ok": True}
        except Exception as e:
            logger.exception("停止录制失败")
            return {"ok": False, "error": str(e)}

    def pause_recording(self) -> dict:
        try:
            if not self._engine._running:
                return {"ok": False, "error": "未在录制"}
            self._engine.pause()
            self._is_paused = True
            return {"ok": True, "is_paused": True}
        except Exception as e:
            logger.exception("暂停录制失败")
            return {"ok": False, "error": str(e)}

    def resume_recording(self) -> dict:
        try:
            if not self._is_paused:
                return {"ok": False, "error": "未暂停"}
            self._engine.resume()
            self._is_paused = False
            return {"ok": True, "is_paused": False}
        except Exception as e:
            logger.exception("恢复录制失败")
            return {"ok": False, "error": str(e)}

    def toggle_privacy(self) -> dict:
        try:
            self._engine.toggle_privacy_mode()
            return {"ok": True, "is_privacy": self._engine.is_privacy_mode}
        except Exception as e:
            logger.exception("切换隐私模式失败")
            return {"ok": False, "error": str(e)}

    # ==================== 报告查看（同步） ====================

    def get_available_dates(self, limit: int = 30) -> list:
        engine = self._engine
        if not engine._db.is_connected:
            return []
        try:
            dates = engine._db.query_available_dates(limit=limit)
        except Exception:
            logger.exception("查询日期列表失败")
            dates = []
        today = datetime.now().strftime("%Y-%m-%d")
        if today not in dates:
            dates.insert(0, today)
        return dates

    def get_reported_dates(self, limit: int = 90) -> list:
        """已生成日报的日期列表（用于日历标记）"""
        engine = self._engine
        if not engine._db.is_connected:
            return []
        try:
            return engine._db.query_reported_dates(limit=limit)
        except Exception:
            logger.exception("查询已报告日期失败")
            return []

    def get_report(self, report_type: str, date: str) -> dict | None:
        """查询已生成的报告（daily/weekly/monthly）"""
        engine = self._engine
        if not engine._db.is_connected:
            return None
        record = None
        try:
            if report_type == "daily":
                record = engine.get_daily_report(date)
            elif report_type in ("weekly", "monthly"):
                record = engine.get_period_report(report_type, date)
        except Exception:
            logger.exception("查询报告失败")
            return None
        if not record:
            return None
        return {
            "report_type": report_type,
            "date": date,
            "markdown": record.structured_report or "",
            "model_used": record.model_used or "",
            "generated_at": record.generated_at or "",
            "token_count": getattr(record, "token_count", 0) or 0,
        }

    def has_data_for_date(self, date: str) -> bool:
        """日报预校验：该日期是否有采集数据"""
        engine = self._engine
        if not engine._db.is_connected:
            return False
        try:
            return bool(engine._db.query_sessions(date=date, limit=1))
        except Exception:
            return False

    # ==================== 报告生成（异步任务） ====================

    def generate_report(self, report_type: str, date: str) -> dict:
        """异步生成报告：立即返回 task_id，前端轮询 get_task_status"""
        with self._lock:
            self._task_seq += 1
            task_id = f"task-{self._task_seq}"
            self._tasks[task_id] = {"status": "pending", "result": None, "error": None}
        threading.Thread(
            target=self._gen_worker,
            args=(task_id, report_type, date),
            daemon=True,
            name=f"GenReport-{task_id}",
        ).start()
        return {"task_id": task_id}

    def get_task_status(self, task_id: str) -> dict | None:
        with self._lock:
            task = self._tasks.get(task_id)
            if not task:
                return None
            result = dict(task)
            # 已完成/失败的任务，读取后自动清理（防止内存单调增长）
            if task["status"] in ("done", "failed"):
                del self._tasks[task_id]
            return result

    def _gen_worker(self, task_id: str, report_type: str, date: str):
        """报告生成工作线程（复刻 gui.py 的 _gen 逻辑）"""
        engine = self._engine
        try:
            self._set_task(task_id, status="running")

            if not engine._report_generator:
                self._set_task(task_id, status="failed",
                               error="AI 层未初始化，请检查 config.yaml 中的 api_key 配置")
                return

            if report_type == "daily" and not self.has_data_for_date(date):
                self._set_task(task_id, status="failed",
                               error=f"{date} 没有采集数据，无法生成日报")
                return

            if report_type == "daily":
                report = engine.generate_daily_report(date=date)
            elif report_type == "weekly":
                report = engine.generate_weekly_report(date=date)
            elif report_type == "monthly":
                report = engine.generate_monthly_report(date=date)
            else:
                self._set_task(task_id, status="failed", error=f"未知报告类型: {report_type}")
                return

            if not report:
                self._set_task(
                    task_id, status="failed",
                    error="生成失败 — 可能原因: 网络不通 / API Key 失效 / 周报月报需先有日报",
                )
                return

            saved_path = self._save_report(report_type, date, report)
            self._set_task(
                task_id, status="done",
                result={"markdown": report, "saved_path": str(saved_path) if saved_path else ""},
            )
            # 日报生成成功后，后台静默生成待办推进建议（不阻断报告返回；仅日报，P2 §4.6）
            if report_type == "daily" and self._engine._todo_extractor:
                threading.Thread(
                    target=self._gen_advices_silent, args=(date,),
                    daemon=True, name="AutoAdvice",
                ).start()
        except Exception as e:
            logger.exception("报告生成工作线程异常")
            self._set_task(task_id, status="failed", error=str(e))

    def _set_task(self, task_id: str, status: str, result=None, error=None):
        with self._lock:
            self._tasks[task_id] = {"status": status, "result": result, "error": error}

    def _save_report(self, report_type: str, target_date: str, report: str) -> Path | None:
        """保存报告到文件（复刻 gui.py:440-465 命名规则）"""
        try:
            report_dir = Path(self._engine._settings.markdown_dir)
            report_dir.mkdir(parents=True, exist_ok=True)

            if report_type == "daily":
                now = datetime.now()
                filename = f"{target_date}_{now.strftime('%H%M%S')}_report.md"
                header = f"# AI 每日报告 - {target_date}"
            elif report_type == "weekly":
                from src.ai.report_generator import _week_range, _week_label
                start, end = _week_range(target_date)
                filename = f"{start}_weekly.md"
                header = f"# AI 周报 - {_week_label(start)} ({start} ~ {end})"
            elif report_type == "monthly":
                from src.ai.report_generator import _month_range, _month_label
                start, end = _month_range(target_date)
                filename = f"{_month_label(start)}_monthly.md"
                header = f"# AI 月报 - {_month_label(start)} ({start} ~ {end})"
            else:
                filename = f"{target_date}_report.md"
                header = f"# AI 报告 - {target_date}"

            report_path = report_dir / filename
            report_path.write_text(f"{header}\n\n{report}", encoding="utf-8")
            return report_path
        except Exception:
            logger.exception("保存报告失败")
            return None

    # ==================== 数据浏览（统计/活动/搜索） ====================

    def get_app_stats(self, range_type: str, date: str) -> dict:
        """应用使用时长统计：range_type = today/week/month"""
        engine = self._engine
        fallback = {"items": [], "total_active": 0,
                    "range": {"start": date, "end": date, "type": range_type}}
        if not engine._db.is_connected:
            return fallback
        try:
            from src.ai.report_generator import _week_range, _month_range
            if range_type == "week":
                start, end = _week_range(date)
            elif range_type == "month":
                start, end = _month_range(date)
            else:
                start = end = date
            items = engine._db.query_app_usage_stats_range(start, end)
            total = sum(it.get("active_seconds", 0) for it in items)
            return {
                "range": {"start": start, "end": end, "type": range_type},
                "items": items,
                "total_active": total,
            }
        except Exception:
            logger.exception("查询应用统计失败")
            return fallback

    def get_sessions(self, date: str) -> list:
        """某日会话列表（含片段计数，便于前端区分有无文本输入）"""
        engine = self._engine
        if not engine._db.is_connected:
            return []
        try:
            rows = engine._db.query_sessions(date=date, limit=500)
            result = []
            for r in rows:
                # 查询该会话的文本片段数
                seg_count = engine._db.count_text_segments(r.id)
                result.append({
                    "id": r.id, "start_time": r.start_time, "end_time": r.end_time,
                    "process_name": r.process_name, "window_title": r.window_title,
                    "category": r.category, "icon": r.icon,
                    "active_seconds": r.active_seconds, "idle_seconds": r.idle_seconds,
                    "is_filtered": r.is_filtered,
                    "segment_count": seg_count,
                })
            return result
        except Exception:
            logger.exception("查询会话列表失败")
            return []

    def get_session_detail(self, session_id: int) -> dict | None:
        """会话详情（含文本片段）"""
        engine = self._engine
        if not engine._db.is_connected:
            return None
        try:
            sess = engine._db.query_session_by_id(session_id)
            if not sess:
                return None
            segs = engine._db.query_text_segments(session_id)
            return {
                "session": {
                    "id": sess.id, "start_time": sess.start_time, "end_time": sess.end_time,
                    "process_name": sess.process_name, "window_title": sess.window_title,
                    "category": sess.category, "icon": sess.icon,
                    "active_seconds": sess.active_seconds, "idle_seconds": sess.idle_seconds,
                },
                "segments": [
                    {
                        "timestamp": s.timestamp, "raw_text": s.raw_text,
                        "source": s.source, "is_filtered": s.is_filtered,
                        "char_count": s.char_count,
                    }
                    for s in segs
                ],
            }
        except Exception:
            logger.exception("查询会话详情失败")
            return None

    def search_text(self, keyword: str, limit: int = 50) -> dict:
        """全文搜索历史输入文本"""
        engine = self._engine
        keyword = (keyword or "").strip()
        if not keyword or not engine._db.is_connected:
            return {"keyword": keyword, "results": []}
        try:
            rows = engine._db.search_text(keyword, limit=limit)
            return {"keyword": keyword, "results": rows}
        except Exception:
            logger.exception("全文搜索失败")
            return {"keyword": keyword, "results": []}

    # ==================== 分类统计 ====================

    def get_category_stats(self, range_type: str, date: str) -> dict:
        """按分类统计使用时长：range_type = today/week/month"""
        engine = self._engine
        fallback = {"items": [], "total_active": 0,
                    "range": {"start": date, "end": date, "type": range_type}}
        if not engine._db.is_connected:
            return fallback
        try:
            from src.ai.report_generator import _week_range, _month_range
            if range_type == "week":
                start, end = _week_range(date)
            elif range_type == "month":
                start, end = _month_range(date)
            else:
                start = end = date
            items = engine._db.query_category_stats(start_date=start, end_date=end)
            total = sum(it.get("active_seconds", 0) for it in items)
            return {
                "range": {"start": start, "end": end, "type": range_type},
                "items": items,
                "total_active": total,
            }
        except Exception:
            logger.exception("查询分类统计失败")
            return fallback

    def backfill_categories(self) -> dict:
        """回填历史会话的分类"""
        try:
            engine = self._engine
            if not engine._db.is_connected:
                return {"ok": False, "error": "数据库未连接"}
            updated = engine._db.backfill_categories()
            return {"ok": True, "updated": updated}
        except Exception as e:
            logger.exception("回填分类失败")
            return {"ok": False, "error": str(e)}

    def get_categories(self) -> list:
        """获取所有预置分类"""
        from src.processor.app_classifier import AppClassifier
        classifier = AppClassifier()
        return classifier.get_all_categories()

    def convert_pinyin(self, text: str) -> dict:
        """将文本中的拼音转换为汉字（离线引擎：DAG→HMM→单字映射，仅展示用）"""
        try:
            from src.processor.pinyin_converter import convert_pinyin_to_hanzi, has_convertible_pinyin
            converted = convert_pinyin_to_hanzi(text)
            return {
                "original": text,
                "converted": converted,
                "has_pinyin": has_convertible_pinyin(text),
                "changed": converted != text,
            }
        except Exception as e:
            logger.exception("拼音转换失败")
            return {"original": text, "converted": text, "has_pinyin": False, "changed": False}

    def convert_pinyin_ai(self, texts: list) -> dict:
        """LLM 增强拼音转汉字（批量一次调用，异步任务，前端轮询 get_task_status）

        Args:
            texts: 原始文本数组（会话详情的全部片段）

        Returns:
            {"task_id": str}；AI 层未初始化时 {"task_id": "", "error": str}
        """
        if not isinstance(texts, list) or not texts:
            return {"task_id": "", "error": "参数必须为非空文本数组"}
        engine = self._engine
        rg = getattr(engine, "_report_generator", None)
        if not rg or not getattr(rg, "_llm", None):
            return {"task_id": "", "error": "AI 层未初始化，请检查 config.yaml 中的 api_key 配置"}

        with self._lock:
            self._task_seq += 1
            task_id = f"task-{self._task_seq}"
            self._tasks[task_id] = {"status": "pending", "result": None, "error": None}
        threading.Thread(
            target=self._convert_pinyin_ai_worker,
            args=(task_id, [str(t) for t in texts]),
            daemon=True,
            name=f"PinyinAI-{task_id}",
        ).start()
        return {"task_id": task_id}

    def _convert_pinyin_ai_worker(self, task_id: str, texts: list):
        """拼音 AI 转换工作线程（失败时前端保留离线引擎结果）"""
        engine = self._engine
        try:
            self._set_task(task_id, status="running")
            from src.ai.pinyin_ai import convert_texts_llm_sync
            llm = engine._report_generator._llm
            results = convert_texts_llm_sync(llm, texts)
            if not results:
                self._set_task(
                    task_id, status="failed",
                    error="AI 转换失败（LLM 不可用或输出无法解析），已保留离线转换结果",
                )
                return
            self._set_task(task_id, status="done", result={"texts": results})
        except Exception as e:
            logger.exception("拼音 AI 转换工作线程异常")
            self._set_task(task_id, status="failed", error=str(e))

    # ==================== 待办事项（提取走异步任务，CRUD 同步） ====================

    def extract_todos(self, report_type: str, date: str) -> dict:
        """异步从报告提取待办：立即返回 task_id，前端轮询 get_task_status

        结果 result: {"extracted": int}
        """
        with self._lock:
            self._task_seq += 1
            task_id = f"task-{self._task_seq}"
            self._tasks[task_id] = {"status": "pending", "result": None, "error": None}
        threading.Thread(
            target=self._extract_todos_worker,
            args=(task_id, report_type, date),
            daemon=True,
            name=f"ExtractTodo-{task_id}",
        ).start()
        return {"task_id": task_id}

    def _extract_todos_worker(self, task_id: str, report_type: str, date: str):
        """待办提取工作线程"""
        engine = self._engine
        try:
            self._set_task(task_id, status="running")
            if not engine._todo_extractor:
                self._set_task(task_id, status="failed",
                               error="AI 层未初始化，请检查 config.yaml 中的 api_key 配置")
                return
            result = engine.extract_todos_from_report(report_type, date)
            if not result.get("ok"):
                self._set_task(task_id, status="failed", error=result.get("error", "提取失败"))
                return
            self._set_task(task_id, status="done",
                           result={"extracted": result.get("extracted", 0)})
        except Exception as e:
            logger.exception("待办提取工作线程异常")
            self._set_task(task_id, status="failed", error=str(e))

    def get_todos(self, status: str | None = None, include_drafts: bool = True,
                  source_ref: str | None = None) -> list:
        """查询待办列表"""
        engine = self._engine
        if not engine._db.is_connected:
            return []
        try:
            rows = engine._db.query_todos(status=status, include_drafts=include_drafts,
                                          source_ref=source_ref)
            return [self._todo_to_dict(t) for t in rows]
        except Exception:
            logger.exception("查询待办列表失败")
            return []

    def get_todo(self, todo_id: int) -> dict | None:
        """查询单个待办"""
        engine = self._engine
        if not engine._db.is_connected:
            return None
        try:
            t = engine._db.query_todo(int(todo_id))
            return self._todo_to_dict(t) if t else None
        except Exception:
            logger.exception("查询待办失败")
            return None

    def add_todo(self, title: str, priority: str = "normal", due_date: str = "",
                 note: str = "") -> dict:
        """手动新建待办（非草稿，直接正式入库）"""
        from src.storage.models import TodoRecord
        engine = self._engine
        if not engine._db.is_connected:
            return {"ok": False, "error": "数据库未连接"}
        title = (title or "").strip()
        if not title:
            return {"ok": False, "error": "待办内容不能为空"}
        try:
            now = datetime.now().isoformat()
            todo_id = engine._db.insert_todo(TodoRecord(
                title=title[:200],
                priority=priority if priority in ("low", "normal", "high", "urgent") else "normal",
                due_date=due_date or "",
                note=note or "",
                source_type="manual",
                is_draft=False,
                created_at=now,
                updated_at=now,
            ))
            return {"ok": True, "id": todo_id}
        except Exception as e:
            logger.exception("新建待办失败")
            return {"ok": False, "error": str(e)}

    def update_todo(self, todo_id: int, fields: dict) -> dict:
        """更新待办字段（status 变 done 自动记录 completed_at）

        Args:
            fields: {title/status/priority/note/due_date/is_draft/...}
        """
        engine = self._engine
        if not engine._db.is_connected:
            return {"ok": False, "error": "数据库未连接"}
        try:
            todo_id = int(todo_id)
            fields = dict(fields or {})
            # progress ↔ status 联动（PRD v4.3 §4.5 / §8 决策3）：
            # 进度调到 100 自动转 done；从 100 降下来且当前是 done 则回退 in_progress。
            # 仅在显式传 progress 时触发；纯拖拽改 status 不动 progress。
            if "progress" in fields:
                try:
                    p = max(0, min(100, int(fields["progress"])))
                except (TypeError, ValueError):
                    p = None
                if p is not None:
                    fields["progress"] = p
                    if p >= 100:
                        fields["status"] = "done"
                    else:
                        cur = engine._db.query_todo(todo_id)
                        if cur and cur.status == "done":
                            fields["status"] = "in_progress"
            status = fields.get("status")
            if status == "done":
                fields.setdefault("completed_at", datetime.now().isoformat())
            elif status in ("pending", "in_progress", "cancelled"):
                fields["completed_at"] = ""
            fields["updated_at"] = datetime.now().isoformat()
            ok = engine._db.update_todo(todo_id, fields)
            return {"ok": ok}
        except Exception as e:
            logger.exception("更新待办失败")
            return {"ok": False, "error": str(e)}

    def adopt_todos(self, todo_ids: list) -> dict:
        """批量采纳草稿待办（is_draft: 1 → 0，转为正式待办）"""
        engine = self._engine
        if not engine._db.is_connected:
            return {"ok": False, "error": "数据库未连接"}
        try:
            now = datetime.now().isoformat()
            adopted = 0
            for tid in (todo_ids or []):
                if engine._db.update_todo(int(tid), {"is_draft": False, "updated_at": now}):
                    adopted += 1
            return {"ok": True, "adopted": adopted}
        except Exception as e:
            logger.exception("采纳待办失败")
            return {"ok": False, "error": str(e)}

    def delete_todo(self, todo_id: int) -> dict:
        """删除待办（软删除：主界面不再显示，归档视图可搜索/恢复）

        同时把删除前完整记录追加到 data/exports/todo_archive_*.md + todo_archive.jsonl
        （append-only 文件归档，恢复/清除都不回改文件）。
        """
        engine = self._engine
        if not engine._db.is_connected:
            return {"ok": False, "error": "数据库未连接"}
        try:
            todo_id = int(todo_id)
            record = engine._db.query_todo(todo_id)
            if not record:
                return {"ok": False, "error": "待办不存在"}
            now = datetime.now().isoformat()
            ok = engine._db.delete_todo(todo_id, deleted_at=now)
            if ok:
                try:
                    from src.storage.data_exporter import DataExporter
                    from src.main import get_app_root

                    exporter = DataExporter(engine._db)
                    exporter.append_todo_archive(
                        record, get_app_root() / "data" / "exports", deleted_at=now
                    )
                except Exception:
                    # 文件归档失败不阻断删除（数据库软删除已生效）
                    logger.exception("待办删除归档写文件失败")
            return {"ok": ok}
        except Exception as e:
            logger.exception("删除待办失败")
            return {"ok": False, "error": str(e)}

    def get_archived_todos(self, keyword: str = "", limit: int = 50, offset: int = 0) -> dict:
        """查询归档（已删除）待办：keyword 模糊匹配标题/备注，按删除时间降序分页"""
        engine = self._engine
        if not engine._db.is_connected:
            return {"ok": False, "error": "数据库未连接", "todos": [], "total": 0}
        try:
            items, total = engine._db.query_archived_todos(
                keyword=str(keyword or "").strip(),
                limit=max(1, min(int(limit or 50), 200)),
                offset=max(0, int(offset or 0)),
            )
            return {"ok": True, "todos": [self._todo_to_dict(t) for t in items], "total": total}
        except Exception as e:
            logger.exception("查询归档待办失败")
            return {"ok": False, "error": str(e), "todos": [], "total": 0}

    def restore_todo(self, todo_id: int) -> dict:
        """恢复归档待办（清空 deleted_at，sort_order 保留 → 回到原看板位置）"""
        engine = self._engine
        if not engine._db.is_connected:
            return {"ok": False, "error": "数据库未连接"}
        try:
            ok = engine._db.restore_todo(int(todo_id))
            return {"ok": ok}
        except Exception as e:
            logger.exception("恢复归档待办失败")
            return {"ok": False, "error": str(e)}

    def purge_todo(self, todo_id: int) -> dict:
        """彻底删除归档待办（真 DELETE，不可恢复；归档文件中的历史记录保留）"""
        engine = self._engine
        if not engine._db.is_connected:
            return {"ok": False, "error": "数据库未连接"}
        try:
            ok = engine._db.purge_todo(int(todo_id))
            return {"ok": ok}
        except Exception as e:
            logger.exception("彻底删除归档待办失败")
            return {"ok": False, "error": str(e)}

    def reorder_todos(self, items) -> dict:
        """批量更新待办排序（拖拽改序，前端算好新 sort_order 后传入）

        Args:
            items: [{"id": int, "sort_order": float}, ...]
        """
        engine = self._engine
        if not engine._db.is_connected:
            return {"ok": False, "error": "数据库未连接"}
        try:
            items = list(items or [])
            if not items:
                return {"ok": True, "updated": 0}
            updated = engine._db.reorder_todos(items)
            return {"ok": True, "updated": updated}
        except Exception as e:
            logger.exception("批量排序失败")
            return {"ok": False, "error": str(e)}

    def get_todo_stats(self) -> dict:
        """待办统计（4 指标：总任务 / 今日待办 / 已延期 / 已完成）

        today 取本机当前日期（口径见 PRD v4.3 §4.7）。数据库未连接时返回零值。
        """
        engine = self._engine
        if not engine._db.is_connected:
            return {"total": 0, "today_pending": 0, "overdue": 0, "done": 0}
        try:
            today = datetime.now().strftime("%Y-%m-%d")
            return engine._db.get_todo_stats(today)
        except Exception:
            logger.exception("待办统计失败")
            return {"total": 0, "today_pending": 0, "overdue": 0, "done": 0}

    # ==================== 待办推进建议（P2 §4.6） ====================

    def get_todo_advices(self) -> list:
        """查询未处理的推进建议（关联 todo 标题，前端展示用）"""
        engine = self._engine
        if not engine._db.is_connected:
            return []
        try:
            return engine._db.query_todo_advices(status="pending")
        except Exception:
            logger.exception("查询推进建议失败")
            return []

    def apply_todo_advice(self, advice_id: int) -> dict:
        """采纳推进建议：按建议类型改待办（start→状态 / progress→进度，触发联动），再标记 applied

        stall 类型采纳=知晓，不改待办。
        """
        engine = self._engine
        if not engine._db.is_connected:
            return {"ok": False, "error": "数据库未连接"}
        try:
            advice = engine._db.query_advice(int(advice_id))
            if not advice:
                return {"ok": False, "error": "建议不存在"}
            if advice["status"] != "pending":
                return {"ok": False, "error": "建议已处理"}
            atype = advice["suggestion_type"]
            tid = advice["todo_id"]
            if atype == "start":
                # 标记进行中（复用 update_todo 的 status 联动：清/记 completed_at）
                self.update_todo(tid, {"status": advice["suggested_status"] or "in_progress"})
            elif atype == "progress":
                # 推进进度（复用 update_todo 的 progress↔done 联动）
                self.update_todo(tid, {"progress": advice["suggested_progress"] or 0})
            # stall：仅标记建议已处理，不动待办
            engine._db.update_advice_status(int(advice_id), "applied")
            return {"ok": True, "applied_type": atype}
        except Exception as e:
            logger.exception("采纳推进建议失败")
            return {"ok": False, "error": str(e)}

    def dismiss_todo_advice(self, advice_id: int) -> dict:
        """忽略推进建议"""
        engine = self._engine
        if not engine._db.is_connected:
            return {"ok": False, "error": "数据库未连接"}
        try:
            ok = engine._db.update_advice_status(int(advice_id), "dismissed")
            return {"ok": ok}
        except Exception as e:
            logger.exception("忽略推进建议失败")
            return {"ok": False, "error": str(e)}

    def generate_todo_advices(self, date: str | None = None) -> dict:
        """异步生成推进建议（手动触发）：立即返回 task_id，前端轮询 get_task_status

        结果 result: {"generated": int}
        """
        with self._lock:
            self._task_seq += 1
            task_id = f"task-{self._task_seq}"
            self._tasks[task_id] = {"status": "pending", "result": None, "error": None}
        target = date or datetime.now().strftime("%Y-%m-%d")
        threading.Thread(
            target=self._gen_advices_worker,
            args=(task_id, target),
            daemon=True,
            name=f"GenAdvice-{task_id}",
        ).start()
        return {"task_id": task_id}

    def _gen_advices_worker(self, task_id: str, date: str):
        """推进建议生成工作线程"""
        try:
            self._set_task(task_id, status="running")
            result = self._engine.generate_todo_advices(date)
            if not result.get("ok"):
                self._set_task(task_id, status="failed", error=result.get("error", "生成失败"))
                return
            self._set_task(task_id, status="done", result={"generated": result.get("generated", 0)})
        except Exception as e:
            logger.exception("推进建议工作线程异常")
            self._set_task(task_id, status="failed", error=str(e))

    def _gen_advices_silent(self, date: str):
        """日报生成成功后静默生成推进建议（失败仅记日志，不打扰用户）"""
        try:
            self._engine.generate_todo_advices(date)
        except Exception:
            logger.exception("日报后自动生成推进建议失败")

    def check_todo_notifications(self) -> dict:
        """手动触发待办提醒检查（逾期/即将到期 toast），返回本次发送数（P3 §4.9）"""
        try:
            return self._engine.check_and_notify_todos()
        except Exception as e:
            logger.exception("待办提醒检查失败")
            return {"ok": False, "error": str(e)}

    @staticmethod
    def _todo_to_dict(t) -> dict:
        """TodoRecord → JSON-able dict（pywebview 不能返回 dataclass）"""
        return {
            "id": t.id,
            "title": t.title,
            "status": t.status,
            "priority": t.priority,
            "note": t.note,
            "due_date": t.due_date,
            "source_type": t.source_type,
            "source_ref": t.source_ref,
            "is_draft": t.is_draft,
            "created_at": t.created_at,
            "updated_at": t.updated_at,
            "completed_at": t.completed_at,
            "sort_order": t.sort_order,
            "progress": t.progress,
            "deleted_at": getattr(t, "deleted_at", "") or "",
        }

    # ==================== API 配置（脱敏） ====================

    def get_api_config(self) -> dict:
        engine = self._engine
        ai = engine._settings.ai
        provider = ai.get("default_provider", "")
        prov_cfg = ai.get(provider, {}) if provider else {}
        api_key = prov_cfg.get("api_key", "")
        has_key = bool(api_key)
        # 脱敏：仅显示末 4 位
        if len(api_key) >= 4:
            key_masked = f"***{api_key[-4:]}"
        elif api_key:
            key_masked = "***"
        else:
            key_masked = ""
        return {
            "provider": provider,
            "base_url": prov_cfg.get("base_url", ""),
            "model": prov_cfg.get("model", ""),
            "has_key": has_key,
            "key_masked": key_masked,
            "ai_available": engine._report_generator is not None,
        }

    def save_api_config(self, provider: str, base_url: str, model: str, api_key: str) -> dict:
        """保存 AI 配置（重启生效，不热重载）

        model/base_url 写入 config.yaml；api_key 写入独立 config/.secrets.yaml（gitignored），
        不明文落盘 config.yaml。api_key 留空则保留已配置的 Key。
        """
        import shutil
        import yaml
        from src.main import get_app_root

        PLACEHOLDER = "your-api-key-here"
        try:
            provider = (provider or "").strip()
            if not provider:
                return {"ok": False, "error": "提供商不能为空"}
            config_path = get_app_root() / "config" / "config.yaml"
            secrets_path = get_app_root() / "config" / ".secrets.yaml"
            if not config_path.exists():
                return {"ok": False, "error": f"配置文件不存在: {config_path}"}

            with open(config_path, "r", encoding="utf-8") as f:
                cfg = yaml.safe_load(f) or {}

            # 备份 config.yaml（现已不含真实 key，备份安全）
            bak = config_path.with_suffix(".yaml.bak")
            shutil.copy2(config_path, bak)

            ai = cfg.setdefault("ai", {})

            # 抢救现有真实 key（可能在 config.yaml 旧版或 .secrets.yaml），统一迁入 .secrets
            old_cfg_key = ai.get(provider, {}).get("api_key", "")
            secrets: dict = {}
            if secrets_path.exists():
                try:
                    with open(secrets_path, "r", encoding="utf-8") as f:
                        secrets = yaml.safe_load(f) or {}
                except Exception:
                    secrets = {}
            old_sec_key = secrets.get(provider, {}).get("api_key", "")
            effective_key = api_key or old_sec_key or (
                old_cfg_key if old_cfg_key and old_cfg_key != PLACEHOLDER else ""
            )

            # config.yaml 只存 model/base_url，api_key 保持占位符
            ai["default_provider"] = provider
            ai[provider] = {
                "api_key": PLACEHOLDER,
                "model": model or "",
                "base_url": (base_url or "").rstrip("/"),
            }

            with open(config_path, "w", encoding="utf-8") as f:
                f.write("# Personal Work Blackbox 配置文件\n")
                f.write("# 由设置页编辑，原注释版本见 config.yaml.bak\n")
                f.write("# API Key 不存于此文件，见 config/.secrets.yaml 或环境变量 {PROVIDER}_API_KEY\n")
                f.write("# 修改后需重启应用生效\n\n")
                yaml.dump(cfg, f, allow_unicode=True, default_flow_style=False, sort_keys=False)

            # 真实 key 写独立 .secrets.yaml（gitignored）
            if effective_key:
                secrets.setdefault(provider, {})["api_key"] = effective_key
                with open(secrets_path, "w", encoding="utf-8") as f:
                    yaml.dump(secrets, f, allow_unicode=True, default_flow_style=False, sort_keys=False)

            return {"ok": True, "restart_needed": True, "backup": str(bak)}
        except Exception as e:
            logger.exception("保存 AI 配置失败")
            return {"ok": False, "error": str(e)}

    def test_api_config(self, provider: str, base_url: str, model: str, api_key: str) -> dict:
        """测试连接（不保存）：TCP 连通性 + 最小 chat 请求验证 Key/模型

        用 max_tokens=1 的轻量请求替代完整 complete()——推理模型（如 glm-4.5-flash）
        不限制 token 时单次回复需 30s+，会触发前端超时误判失败；轻量请求 2-3s 即可验证 Key。
        """
        import httpx
        from src.ai.llm_client import OpenAICompatibleProvider

        try:
            if not (base_url and model and api_key):
                return {"ok": False, "error": "Base URL / 模型 / API Key 不能为空"}
            p = OpenAICompatibleProvider(
                provider or "test",
                {"api_key": api_key, "model": model, "base_url": base_url},
            )
            ok, msg = p.test_connectivity()
            if not ok:
                return {"ok": False, "error": msg}

            # 轻量验证：max_tokens=1 最小请求，只验 Key/模型有效（不生成完整回复）
            resp = httpx.post(
                f"{p._base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={"model": model, "messages": [{"role": "user", "content": "hi"}], "max_tokens": 1},
                timeout=30,
            )
            resp.raise_for_status()
            return {"ok": True, "detail": "连接成功，API Key 与模型有效"}
        except httpx.HTTPStatusError as e:
            return {"ok": False, "error": f"API 返回错误 {e.response.status_code}：{e.response.text[:120]}"}
        except Exception as e:
            logger.exception("测试连接失败")
            return {"ok": False, "error": f"连接失败: {type(e).__name__}: {e}"}

    # ==================== 辅助 ====================

    def open_report_file(self, report_type: str, date: str) -> dict:
        import os
        report_dir = Path(self._engine._settings.markdown_dir)
        if report_type == "daily":
            files = sorted(report_dir.glob(f"{date}_*_report.md"), reverse=True)
        elif report_type == "weekly":
            from src.ai.report_generator import _week_range
            start, _ = _week_range(date)
            files = sorted(report_dir.glob(f"{start}_weekly.md"), reverse=True)
        elif report_type == "monthly":
            from src.ai.report_generator import _month_label
            label = _month_label(date)
            files = sorted(report_dir.glob(f"{label}_monthly.md"), reverse=True)
        else:
            files = []
        if files:
            os.startfile(str(files[0]))
            return {"ok": True, "path": files[0].name}
        return {"ok": False, "error": "报告文件不存在"}

    def open_data_dir(self) -> dict:
        import os
        # 数据目录 = 数据库所在目录（不再依赖 markdown_dir.parent，
        # 工作日志已迁至 logs/daily/，其父目录不是 data/）
        data_dir = Path(self._engine._settings.db_path).parent
        data_dir.mkdir(parents=True, exist_ok=True)
        os.startfile(str(data_dir.resolve()))
        return {"ok": True}

    def list_screenshots(self, date: str = "") -> dict:
        """列出截图（含缩略图与 OCR 文字），供界面回看"""
        import base64
        import io
        from PIL import Image

        cfg = self._engine._settings.get("screenshot", {}) or {}
        raw_dir = str(cfg.get("dir", "./logs/screenshots"))
        shot_dir = Path(raw_dir)
        if not shot_dir.is_absolute():
            shot_dir = Path(self._engine._settings._app_root) / raw_dir
        if not shot_dir.exists():
            return {"ok": True, "items": []}

        pattern = f"{date}/*.jpg" if date else "*/*.jpg"
        files = sorted(shot_dir.glob(pattern), reverse=True)[:60]

        # 关联 OCR 文字
        ocr_map: dict[str, dict] = {}
        try:
            if date:
                records = self._engine._db.query_ocr_records_by_date(date, limit=200)
            else:
                records = []
                with self._engine._db._cursor() as cur:
                    cur.execute(
                        """SELECT timestamp, process_name, window_title, content,
                                  is_cad, summary, image_path FROM ocr_records
                           ORDER BY timestamp DESC LIMIT 200"""
                    )
                    for r in cur.fetchall():
                        records.append({
                            "timestamp": r[0], "process": r[1] or "",
                            "window": r[2] or "", "text": r[3] or "",
                            "is_cad": bool(r[4]), "summary": r[5] or "",
                            "image": r[6] or "",
                        })
            ocr_map = {r.get("image", ""): r for r in records}
        except Exception:
            pass

        # 中文分类（截图数量少，复用一个分类器实例）
        try:
            from src.processor.app_classifier import AppClassifier
            shot_classifier = AppClassifier()
        except Exception:
            shot_classifier = None

        items = []
        for path in files:
            item: dict = {
                "name": path.name,
                "date": path.parent.name,
                "time": path.stem.split("_")[0],
                "path": str(path),
                "size": path.stat().st_size,
            }
            try:
                img = Image.open(path)
                item["width"], item["height"] = img.size
                img.thumbnail((320, 200))
                if img.mode not in ("RGB", "L"):
                    img = img.convert("RGB")
                buf = io.BytesIO()
                img.save(buf, format="JPEG", quality=70)
                item["thumb"] = "data:image/jpeg;base64," + base64.b64encode(
                    buf.getvalue()
                ).decode("ascii")
            except Exception:
                item["thumb"] = ""
            rec = ocr_map.get(str(path))
            if rec:
                item["text"] = rec.get("text", "")
                item["summary"] = rec.get("summary", "")
                item["process"] = rec.get("process", "")
                item["window"] = rec.get("window", "")
                item["isCad"] = bool(rec.get("is_cad"))
                # 截图卡片显示中文分类而非进程名
                if shot_classifier:
                    try:
                        cat, icon = shot_classifier.classify(
                            rec.get("process", ""), rec.get("window", "")
                        )
                        item["category"] = cat
                        item["icon"] = icon
                    except Exception:
                        pass
            items.append(item)

        return {"ok": True, "items": items}

    def capture_screenshot_now(self) -> dict:
        """立即截一张活动窗口（遵守隐私门控）"""
        try:
            ok = self._engine.capture_screenshot_now()
            return {"ok": bool(ok)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def export_data(self, format: str, data_type: str, date: str | None = None) -> dict:
        """导出数据
        
        Args:
            format: csv / json
            data_type: sessions / segments
            date: 指定日期（可选）
        """
        try:
            from src.storage.data_exporter import DataExporter
            from src.main import get_app_root
            
            exporter = DataExporter(self._engine._db)
            
            # 导出到 data/exports/ 目录
            export_dir = get_app_root() / "data" / "exports"
            export_dir.mkdir(parents=True, exist_ok=True)
            
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            suffix = f"_{date}" if date else "_all"
            filename = f"export_{data_type}{suffix}_{timestamp}.{format}"
            output_path = export_dir / filename
            
            if data_type == "sessions":
                if format == "csv":
                    path = exporter.export_sessions_csv(date=date, output_path=output_path)
                elif format == "json":
                    path = exporter.export_sessions_json(date=date, output_path=output_path)
                else:
                    return {"ok": False, "error": f"不支持的格式: {format}"}
            elif data_type == "segments":
                if format == "csv":
                    path = exporter.export_text_segments_csv(date=date, output_path=output_path)
                elif format == "json":
                    # segments JSON = sessions JSON 的简化版
                    path = exporter.export_sessions_json(date=date, output_path=output_path)
                else:
                    return {"ok": False, "error": f"不支持的格式: {format}"}
            else:
                return {"ok": False, "error": f"不支持的数据类型: {data_type}"}
            
            return {"ok": True, "path": str(path), "filename": filename}
        except Exception as e:
            logger.exception("导出数据失败")
            return {"ok": False, "error": str(e)}

    def analyze_report(self, report_type: str, date: str) -> dict:
        """异步提取报告时间分布并生成环形图 SVG：立即返回 task_id，前端轮询 get_task_status

        结果 result: {"time_dist": [...], "svg": "..."}
        LLM 失败/无数据时 result.time_dist 为空、svg 为空串（前端隐藏图区）。
        """
        with self._lock:
            self._task_seq += 1
            task_id = f"task-{self._task_seq}"
            self._tasks[task_id] = {"status": "pending", "result": None, "error": None}
        threading.Thread(
            target=self._analyze_report_worker,
            args=(task_id, report_type, date),
            daemon=True,
            name=f"AnalyzeReport-{task_id}",
        ).start()
        return {"task_id": task_id}

    def _analyze_report_worker(self, task_id: str, report_type: str, date: str):
        """时间分布提取工作线程"""
        try:
            from src.storage.report_exporter import render_donut_svg

            self._set_task(task_id, status="running")
            result = self._engine.extract_timedist_from_report(report_type, date)
            time_dist = result.get("time_dist", []) if result.get("ok") else []
            svg = render_donut_svg(time_dist) if time_dist else ""
            self._set_task(task_id, status="done",
                           result={"time_dist": time_dist, "svg": svg})
        except Exception as e:
            logger.exception("时间分布提取工作线程异常")
            self._set_task(task_id, status="failed", error=str(e))

    def export_report(self, format: str, report_type: str, date: str) -> dict:
        """导出报告为单文件 HTML（PDF 走前端 window.print，不经此接口）

        Args:
            format: html（其他值回退提示用前端打印）
            report_type: daily / weekly / monthly
            date: 报告日期
        """
        try:
            from src.storage.report_exporter import render_report_html
            from src.main import get_app_root

            rep = self.get_report(report_type, date)
            if not rep or not rep.get("markdown"):
                return {"ok": False, "error": "报告不存在或无内容，请先生成报告"}
            if format != "html":
                return {"ok": False, "error": "PDF 请点「导出 PDF」用打印另存"}

            # 尝试提取时间分布生成环形图（失败降级为无图，不阻断导出）
            time_dist = []
            try:
                td_result = self._engine.extract_timedist_from_report(report_type, date)
                if td_result.get("ok"):
                    time_dist = td_result.get("time_dist", [])
            except Exception:
                logger.exception("导出时提取时间分布失败，导出无图版本")

            type_label = {"daily": "日报", "weekly": "周报", "monthly": "月报"}.get(report_type, "报告")
            title = f"职迹{type_label} · {date}"
            parts = []
            if rep.get("model_used"):
                parts.append(f"模型 {rep['model_used']}")
            if rep.get("generated_at"):
                parts.append(f"生成于 {rep['generated_at'][:16].replace('T', ' ')}")
            subtitle = " · ".join(parts)

            export_dir = get_app_root() / "data" / "exports"
            export_dir.mkdir(parents=True, exist_ok=True)
            filename = f"export_{report_type}_{date}_report.html"
            path = export_dir / filename
            path.write_text(
                render_report_html(rep["markdown"], title, subtitle, time_dist=time_dist),
                encoding="utf-8",
            )
            return {"ok": True, "path": str(path), "filename": filename}
        except Exception as e:
            logger.exception("导出报告失败")
            return {"ok": False, "error": str(e)}

    def export_todos(self, status: str | None = None, include_drafts: bool = True) -> dict:
        """导出待办列表为 CSV（utf-8-sig，Excel/飞书多维表格直接打开）

        弹原生保存对话框让用户选保存位置；取消则不导出。

        Args:
            status: 按状态过滤（None = 全部），与待办视图当前筛选一致
            include_drafts: 是否包含草稿区
        """
        try:
            from src.storage.data_exporter import DataExporter

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            default_name = f"export_todos_{timestamp}.csv"
            save_path = self._pick_save_path(default_name, ("CSV Files (*.csv)",))
            if save_path is None:
                return {"ok": False, "cancelled": True}
            # 对话框可能不带扩展名，补 .csv
            if not save_path.lower().endswith(".csv"):
                save_path += ".csv"

            rows = self._engine._db.query_todos(status=status, include_drafts=include_drafts)
            exporter = DataExporter(self._engine._db)
            path = exporter.export_todos_csv(rows, output_path=Path(save_path))
            return {"ok": True, "path": str(path), "filename": Path(path).name, "count": len(rows)}
        except Exception as e:
            logger.exception("导出待办失败")
            return {"ok": False, "error": str(e)}

    def export_todos_json(self, status: str | None = None, include_drafts: bool = True) -> dict:
        """导出待办列表为 JSON 全量备份（P4 §4.10，含 status/priority/sort_order/progress 全字段）

        弹原生保存对话框让用户选位置；取消则不导出。便于跨库迁移 / 换机恢复。
        """
        try:
            from src.storage.data_exporter import DataExporter

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            default_name = f"export_todos_{timestamp}.json"
            save_path = self._pick_save_path(default_name, ("JSON Files (*.json)",))
            if save_path is None:
                return {"ok": False, "cancelled": True}
            if not save_path.lower().endswith(".json"):
                save_path += ".json"

            rows = self._engine._db.query_todos(status=status, include_drafts=include_drafts)
            exporter = DataExporter(self._engine._db)
            path = exporter.export_todos_json(rows, output_path=Path(save_path))
            return {"ok": True, "path": str(path), "filename": Path(path).name, "count": len(rows)}
        except Exception as e:
            logger.exception("导出待办 JSON 失败")
            return {"ok": False, "error": str(e)}

    def import_todos_json(self, mode: str = "append") -> dict:
        """从 JSON 全量备份导入待办（P4 §4.10）

        弹原生打开文件对话框选 JSON；mode=append(同标题跳过,默认安全) / merge(同标题更新内容)。
        """
        try:
            from src.storage.data_exporter import DataExporter

            open_path = self._pick_open_path(("JSON Files (*.json)",))
            if open_path is None:
                return {"ok": False, "cancelled": True}
            exporter = DataExporter(self._engine._db)
            return exporter.import_todos_json(Path(open_path), mode=mode)
        except Exception as e:
            logger.exception("导入待办 JSON 失败")
            return {"ok": False, "error": str(e)}

    def _pick_save_path(self, save_filename: str, file_types: tuple[str, ...]) -> str | None:
        """弹 pywebview 原生保存对话框，返回用户选定的路径（取消返回 None）

        无窗口引用时回退 None（调用方按取消处理）。
        """
        if not self._window:
            logger.warning("无 pywebview 窗口引用，跳过保存对话框")
            return None
        try:
            import webview

            result = self._window.create_file_dialog(
                webview.FileDialog.SAVE,
                save_filename=save_filename,
                file_types=file_types,
            )
            if not result:
                return None
            return result[0]
        except Exception:
            logger.exception("保存对话框异常")
            return None

    def _pick_open_path(self, file_types: tuple[str, ...]) -> str | None:
        """弹 pywebview 原生打开文件对话框，返回用户选定的路径（取消返回 None）

        无窗口引用时回退 None。供 JSON 导入等场景使用。
        """
        if not self._window:
            logger.warning("无 pywebview 窗口引用，跳过打开对话框")
            return None
        try:
            import webview

            result = self._window.create_file_dialog(webview.FileDialog.OPEN, file_types=file_types)
            if not result:
                return None
            return result[0]
        except Exception:
            logger.exception("打开文件对话框异常")
            return None

    @staticmethod
    def _reveal_with_shell(path) -> bool:
        """用 Shell API 打开所在目录并选中文件（Windows 官方做法）。

        比 `explorer /select` 可靠：explorer 的参数解析不是标准解析，
        路径含中文/空格时 `"/select,C:\\a b\\x.jpg"` 会让 /select 失效、
        实际打开「文档」或其它默认位置（2026-12-02 实测复现）。
        """
        import ctypes
        from ctypes import wintypes

        try:
            shell32 = ctypes.WinDLL("shell32", use_last_error=True)
            ole32 = ctypes.WinDLL("ole32", use_last_error=True)

            shell32.SHParseDisplayName.argtypes = [
                wintypes.LPCWSTR,
                ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_void_p),
                wintypes.DWORD,
                ctypes.POINTER(wintypes.DWORD),
            ]
            shell32.SHParseDisplayName.restype = ctypes.c_long
            shell32.SHOpenFolderAndSelectItems.argtypes = [
                ctypes.c_void_p,
                ctypes.c_uint,
                ctypes.c_void_p,
                ctypes.c_uint,
            ]
            shell32.SHOpenFolderAndSelectItems.restype = ctypes.c_long

            hr_init = ole32.CoInitialize(None)
            pidl = ctypes.c_void_p()
            try:
                hr = shell32.SHParseDisplayName(
                    str(path), None, ctypes.byref(pidl), 0, None
                )
                if hr != 0 or not pidl.value:
                    logger.warning("SHParseDisplayName 失败: hr=0x%X", hr & 0xFFFFFFFF)
                    return False
                hr2 = shell32.SHOpenFolderAndSelectItems(pidl, 0, None, 0)
                if hr2 != 0:
                    logger.warning(
                        "SHOpenFolderAndSelectItems 失败: hr=0x%X", hr2 & 0xFFFFFFFF
                    )
                    return False
                return True
            finally:
                if pidl.value:
                    ole32.CoTaskMemFree(pidl)
                if hr_init in (0, 1):  # S_OK / S_FALSE
                    ole32.CoUninitialize()
        except Exception:
            logger.warning("Shell 定位文件异常，将降级为打开所在目录", exc_info=True)
            return False

    def reveal_path(self, path: str) -> dict:
        """在系统资源管理器中定位到指定文件"""
        import os
        from pathlib import Path as _Path

        try:
            target = _Path(path)
            if not target.exists():
                logger.warning("定位文件失败，路径不存在: %s", path)
                return {"ok": False, "error": f"文件不存在：{path}"}

            if target.is_dir():
                os.startfile(str(target))
                return {"ok": True}

            if self._reveal_with_shell(target):
                return {"ok": True}

            # 降级：至少打开所在目录（文件可见，只是不自动选中）
            os.startfile(str(target.parent))
            return {"ok": True}
        except Exception as e:
            logger.exception("定位文件失败")
            return {"ok": False, "error": str(e)}

    # ==================== 专注模式 ====================

    def start_focus_session(self, goal: str, duration_minutes: int) -> dict:
        """启动专注会话"""
        try:
            engine = self._engine
            if not engine._focus_mode:
                return {"ok": False, "error": "专注模式未初始化"}
            session = engine._focus_mode.start_focus_session(goal, duration_minutes)
            return {"ok": True, "session": session.to_dict()}
        except Exception as e:
            logger.exception("启动专注会话失败")
            return {"ok": False, "error": str(e)}

    def stop_focus_session(self) -> dict:
        """停止专注会话"""
        try:
            engine = self._engine
            if not engine._focus_mode:
                return {"ok": False, "error": "专注模式未初始化"}
            result = engine._focus_mode.stop_focus_session()
            return {"ok": True, "session": result}
        except Exception as e:
            logger.exception("停止专注会话失败")
            return {"ok": False, "error": str(e)}

    def get_focus_session(self) -> dict | None:
        """获取当前专注会话状态"""
        try:
            engine = self._engine
            if not engine._focus_mode:
                return None
            return engine._focus_mode.get_focus_session()
        except Exception:
            return None

    def get_daily_efficiency(self) -> dict:
        """获取今日效率统计"""
        try:
            engine = self._engine
            if not engine._focus_mode:
                return {"work_seconds": 0, "distraction_seconds": 0, "goal_progress": 0}
            return engine._focus_mode.get_daily_stats()
        except Exception:
            return {"work_seconds": 0, "distraction_seconds": 0, "goal_progress": 0}

    def set_daily_goal(self, minutes: int) -> dict:
        """设置每日工作目标"""
        try:
            engine = self._engine
            if not engine._focus_mode:
                return {"ok": False, "error": "专注模式未初始化"}
            engine._focus_mode.set_daily_goal(minutes)
            return {"ok": True, "daily_goal_minutes": minutes}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ==================== 隐私告知同意状态 ====================

    def get_consent_status(self) -> dict:
        """检查用户是否已同意隐私告知"""
        import os
        from src.main import get_app_root
        consent_file = get_app_root() / "data" / ".consent"
        if consent_file.exists():
            try:
                import json
                data = json.loads(consent_file.read_text(encoding="utf-8"))
                return {"consented": True, "window_only": data.get("window_only", False), "timestamp": data.get("timestamp", "")}
            except Exception:
                pass
        return {"consented": False, "window_only": False, "timestamp": ""}

    def set_consent(self, window_only: bool) -> dict:
        """记录用户同意隐私告知"""
        import json
        from datetime import datetime
        from src.main import get_app_root
        try:
            consent_file = get_app_root() / "data" / ".consent"
            consent_file.parent.mkdir(parents=True, exist_ok=True)
            data = {
                "consented": True,
                "window_only": bool(window_only),
                "timestamp": datetime.now().isoformat(),
            }
            consent_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            return {"ok": True}
        except Exception as e:
            logger.exception("保存同意状态失败")
            return {"ok": False, "error": str(e)}

    # ==================== 速记 CRUD（v5.4：+标签 / +洞察收件箱双写） ====================

    def _inbox_dir(self) -> str:
        """当前洞察收件箱目录（取自 config.yaml 的 insight.inbox_dir，空 = 不落盘）"""
        try:
            return str(self._engine._settings.get("insight.inbox_dir", "") or "").strip()
        except Exception:
            return ""

    def get_notes(self, limit: int = 100, offset: int = 0, tag: str = "") -> list[dict]:
        """获取速记列表（tag 非空时按标签过滤，v5.4）"""
        try:
            return self._engine._db.query_notes(limit=limit, offset=offset, tag=tag)
        except Exception as e:
            logger.exception("查询速记失败")
            return []

    def add_note(self, content: str, source: str = "manual", source_ref: str = "",
                 linked_todo_id: int | None = None, pinned: bool = False,
                 tags: str = "") -> dict:
        """新增速记

        v5.4：支持标签；若配置了洞察收件箱，保存后同步落盘一份 Markdown
        （供「每日洞察」AI 蒸馏流程消费）。落盘失败不影响入库。
        """
        try:
            from src.storage.insight_capture import normalize_tags, save_to_inbox

            content = (content or "").strip()
            if not content:
                return {"ok": False, "error": "速记内容不能为空"}
            tags_norm = normalize_tags(tags)
            note_id = self._engine._db.insert_note(
                content, source, source_ref, linked_todo_id, pinned, tags_norm
            )
            inbox_path = ""
            inbox_dir = self._inbox_dir()
            if inbox_dir:
                inbox_path = save_to_inbox(
                    content, tags_norm, datetime.now().isoformat(), inbox_dir
                )
            return {"ok": True, "id": note_id, "tags": tags_norm, "inbox_path": inbox_path}
        except Exception as e:
            logger.exception("新增速记失败")
            return {"ok": False, "error": str(e)}

    def update_note(self, note_id: int, fields: dict) -> dict:
        """更新速记字段（tags 会自动归一化）"""
        try:
            fields = dict(fields or {})
            if "tags" in fields:
                from src.storage.insight_capture import normalize_tags

                fields["tags"] = normalize_tags(fields["tags"])
            ok = self._engine._db.update_note(note_id, fields)
            return {"ok": ok}
        except Exception as e:
            logger.exception("更新速记失败")
            return {"ok": False, "error": str(e)}

    def delete_note(self, note_id: int) -> dict:
        """删除速记（软删除）"""
        try:
            ok = self._engine._db.delete_note(note_id)
            return {"ok": ok}
        except Exception as e:
            logger.exception("删除速记失败")
            return {"ok": False, "error": str(e)}

    def get_note_stats(self) -> dict:
        """速记统计（今日/本周/累计/置顶）+ 收件箱连接状态（v5.4）"""
        try:
            from src.storage.insight_capture import inbox_status

            stats = self._engine._db.get_note_stats()
            inbox_dir = self._inbox_dir()
            stats["inbox"] = inbox_status(inbox_dir)
            stats["inbox_dir"] = inbox_dir
            return {"ok": True, **stats}
        except Exception as e:
            logger.exception("速记统计失败")
            return {"ok": False, "error": str(e)}

    def get_note_tags(self) -> list[dict]:
        """标签云数据：全部标签及出现次数（v5.4）"""
        try:
            return self._engine._db.list_note_tags()
        except Exception as e:
            logger.exception("统计速记标签失败")
            return []

    def get_insight_config(self) -> dict:
        """读取洞察收件箱配置与连接状态（v5.4）"""
        try:
            from src.storage.insight_capture import inbox_status

            inbox_dir = self._inbox_dir()
            return {"ok": True, "inbox_dir": inbox_dir, "status": inbox_status(inbox_dir)}
        except Exception as e:
            logger.exception("读取洞察配置失败")
            return {"ok": False, "error": str(e)}

    def save_insight_config(self, inbox_dir: str = "") -> dict:
        """保存洞察收件箱目录（写入 config.yaml 并热重载，无需重启；v5.4）"""
        import shutil
        import yaml
        from src.main import get_app_root
        from src.storage.insight_capture import inbox_status

        try:
            inbox_dir = str(inbox_dir or "").strip()
            if inbox_dir:
                Path(inbox_dir).mkdir(parents=True, exist_ok=True)
            config_path = get_app_root() / "config" / "config.yaml"
            if not config_path.exists():
                return {"ok": False, "error": f"配置文件不存在: {config_path}"}
            with open(config_path, "r", encoding="utf-8") as f:
                cfg = yaml.safe_load(f) or {}
            shutil.copy2(config_path, config_path.with_suffix(".yaml.bak"))
            cfg.setdefault("insight", {})["inbox_dir"] = inbox_dir
            with open(config_path, "w", encoding="utf-8") as f:
                f.write("# Personal Work Blackbox 配置文件\n")
                f.write("# 由设置页/速记页编辑，原注释版本见 config.yaml.bak\n")
                f.write("# API Key 不存于此文件，见 config/.secrets.yaml 或环境变量 {PROVIDER}_API_KEY\n\n")
                yaml.dump(cfg, f, allow_unicode=True, default_flow_style=False, sort_keys=False)
            # 热生效：先直接改当前引擎持有的配置对象（确定生效），
            # 再尽力重载全局单例（多实例场景下保持一致）
            try:
                self._engine._settings.config.setdefault("insight", {})["inbox_dir"] = inbox_dir
            except Exception:
                logger.exception("更新内存配置失败（下次启动仍会生效）")
            try:
                from src.config.settings import Settings

                Settings.get_instance().reload()
            except Exception:
                logger.debug("重载全局配置跳过", exc_info=True)
            return {"ok": True, "inbox_dir": inbox_dir, "status": inbox_status(inbox_dir)}
        except Exception as e:
            logger.exception("保存洞察配置失败")
            return {"ok": False, "error": str(e)}

    # ==================== 项目 CRUD ====================

    def get_projects(self) -> list[dict]:
        """获取项目列表"""
        try:
            return self._engine._db.query_projects(include_archived=False)
        except Exception as e:
            logger.exception("查询项目失败")
            return []

    def add_project(self, name: str, color: str = "#007AFF", icon: str = "📁",
                    description: str = "") -> dict:
        """新增项目"""
        try:
            pid = self._engine._db.insert_project(name, color, icon, description)
            return {"ok": True, "id": pid}
        except Exception as e:
            logger.exception("新增项目失败")
            return {"ok": False, "error": str(e)}

    def update_project(self, project_id: int, fields: dict) -> dict:
        """更新项目字段"""
        try:
            ok = self._engine._db.update_project(project_id, fields)
            return {"ok": ok}
        except Exception as e:
            logger.exception("更新项目失败")
            return {"ok": False, "error": str(e)}

    def delete_project(self, project_id: int) -> dict:
        """归档项目"""
        try:
            ok = self._engine._db.delete_project(project_id)
            return {"ok": ok}
        except Exception as e:
            logger.exception("归档项目失败")
            return {"ok": False, "error": str(e)}

    # ==================== 驾驶舱聚合 ====================

    def get_dashboard_summary(self) -> dict:
        """获取驾驶舱摘要数据"""
        try:
            today = datetime.now().strftime("%Y-%m-%d")
            return self._engine._db.query_dashboard_summary(today)
        except Exception as e:
            logger.exception("获取驾驶舱摘要失败")
            return {"today_seconds": 0, "today_segments": 0, "todo_total": 0,
                    "todo_pending": 0, "todo_overdue": 0, "todo_done": 0,
                    "note_count": 0, "note_pinned": 0, "recent_reports": [],
                    "available_dates": []}

    # ==================== 周度洞察（v5.1） ====================

    def get_weekly_insights(self, date: str | None = None) -> dict:
        """读取本周洞察缓存（无缓存时返回空，前端再触发生成）"""
        try:
            rg = self._engine._report_generator
            if not rg:
                return {"ok": False, "error": "AI 层未初始化", "insights": []}
            result = rg.get_weekly_insights(date)
            if not result:
                return {"ok": True, "cached": False, "insights": []}
            result["cached"] = True
            return result
        except Exception as e:
            logger.exception("读取周度洞察失败")
            return {"ok": False, "error": str(e), "insights": []}

    def generate_weekly_insights(self, date: str | None = None) -> dict:
        """异步生成周度洞察：立即返回 task_id，前端轮询 get_task_status"""
        with self._lock:
            self._task_seq += 1
            task_id = f"task-{self._task_seq}"
            self._tasks[task_id] = {"status": "pending", "result": None, "error": None}
        threading.Thread(
            target=self._gen_insights_worker,
            args=(task_id, date),
            daemon=True,
            name=f"GenInsights-{task_id}",
        ).start()
        return {"task_id": task_id}

    def _gen_insights_worker(self, task_id: str, date: str | None):
        """洞察生成工作线程（LLM 优先，本地统计兜底）"""
        engine = self._engine
        try:
            self._set_task(task_id, status="running")
            rg = engine._report_generator
            if not rg:
                self._set_task(task_id, status="failed", error="AI 层未初始化，请检查 config.yaml 中的 api_key 配置")
                return

            goal_minutes = getattr(engine._focus_mode, "_daily_goal_minutes", 480)
            result = rg.generate_weekly_insights_sync(date, goal_minutes)
            if not result:
                self._set_task(task_id, status="failed", error="本周与上周均无采集数据，无法生成洞察")
                return
            self._set_task(task_id, status="done", result={"insights_data": result})
        except Exception as e:
            logger.exception("周度洞察工作线程异常")
            self._set_task(task_id, status="failed", error=str(e))

    # ==================== 全局搜索 ====================

    def global_search(self, keyword: str, limit: int = 20) -> dict:
        """全局搜索：跨文本片段、速记、待办、报告"""
        empty = {"text_segments": [], "notes": [], "todos": [], "reports": []}
        try:
            if not keyword.strip():
                return empty
            return self._engine._db.global_search(keyword.strip(), limit)
        except Exception as e:
            logger.exception("全局搜索失败")
            return empty

    def shutdown(self) -> None:
        try:
            self._engine.shutdown()
        except Exception:
            logger.exception("shutdown 异常")
