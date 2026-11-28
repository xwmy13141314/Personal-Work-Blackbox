"""活动窗口截图采集 + 本地 OCR + 变化检测（2026-11-28 新增）

设计要点
--------
* 只截当前活动窗口，不录桌面其它区域，不跨屏。
* 全局默认 30 分钟一张；CAD/Creo 等自绘应用 10 分钟一张（画面变化才落盘）。
* 借鉴 Windrecorder 的变化检测：缩略图灰度差低于阈值时不保存、不调 OCR。
* OCR 用 RapidOCR（onnxruntime 本地模型），零 API 成本。
* 隐私模式、应用黑名单、聊天窗口一律跳过（由调用方 should_capture 门控）。
* 独立 daemon 线程运行，不阻塞键盘钩子与窗口追踪。
"""

from __future__ import annotations

import logging
import shutil
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

logger = logging.getLogger(__name__)

# 聊天窗口默认不截图（可在配置里 exclude_chat: false 打开）
_CHAT_PROCESSES = frozenset({
    "weixin.exe", "wechatappex.exe", "qq.exe", "qqex.exe",
    "dingtalk.exe", "dingtalkdoc.exe", "feishu.exe", "alimail.exe",
})

# 系统界面与应用自身不截图（锁屏、登录框、自己截自己都没有工作价值）
# 与会话管理器共用同一份名单，避免两处维护不一致
from src.processor.system_processes import ALL_SKIP_PROCESSES as _SKIP_PROCESSES


class ScreenshotCapture:
    """定时活动窗口截图与 OCR"""

    def __init__(
        self,
        settings,
        db,
        get_context: Callable[[], object | None],
        should_capture: Callable[[], bool],
        on_summary: Callable | None = None,
    ):
        self._settings = settings
        self._db = db
        self._get_context = get_context
        self._should_capture = should_capture
        self._on_summary = on_summary  # P2：CAD 画面变化后的 AI 概要回调

        cfg = settings.get("screenshot", {}) or {}
        self._enabled = bool(cfg.get("enabled", True))
        self._interval = max(1, int(cfg.get("interval_minutes", 30))) * 60
        self._cad_interval = max(1, int(cfg.get("cad_interval_minutes", 10))) * 60
        self._retention_days = max(1, int(cfg.get("retention_days", 90)))
        self._max_bytes = max(1, int(cfg.get("max_size_mb", 1024))) * 1024 * 1024
        self._ocr_enabled = bool(cfg.get("ocr_enabled", True))
        self._change_threshold = float(cfg.get("change_threshold", 12))
        self._cad_ai_summary = bool(cfg.get("cad_ai_summary", True))
        self._exclude_chat = bool(cfg.get("exclude_chat", True))
        self._cad_processes = {
            str(p).lower() for p in cfg.get("cad_processes", [])
        }

        raw_dir = str(cfg.get("dir", "./logs/screenshots"))
        self._dir = Path(raw_dir)
        if not self._dir.is_absolute():
            root = getattr(settings, "_app_root", None) or Path.cwd()
            self._dir = Path(root) / raw_dir
        self._dir.mkdir(parents=True, exist_ok=True)

        self._running = False
        self._thread: threading.Thread | None = None
        self._ocr = None
        self._last_thumbs: dict[tuple, object] = {}
        self._last_capture: dict[tuple, float] = {}
        self._lock = threading.Lock()

        # 变化检测与 OCR 都依赖 numpy/cv2/onnxruntime，这些外挂在应用根 vendor/，
        # 不打包进 exe（保持 38MB 轻量）。启动即挂载，避免变化检测静默降级。
        self._vendor_dir = self._ensure_vendor_on_path()

        logger.info(
            "截图采集已配置: 全局 %d 分钟 / CAD %d 分钟 / OCR=%s / 保留 %d 天 %dMB",
            self._interval // 60, self._cad_interval // 60,
            self._ocr_enabled, self._retention_days, self._max_bytes // 1024 // 1024,
        )

    def _ensure_vendor_on_path(self) -> Path | None:
        """把应用根 vendor/ 追加到 sys.path（OCR / numpy / cv2 外挂依赖）。

        frozen exe 里 __file__ 指向 _MEI 临时目录，必须优先用 settings._app_root；
        append 到末尾，保证 exe 内已打包的 PIL/yaml 等优先于 vendor 同名包。
        """
        import sys

        candidates: list[Path] = []
        root = getattr(self._settings, "_app_root", None)
        if root:
            candidates.append(Path(root) / "vendor")
        candidates.append(Path(__file__).resolve().parents[2] / "vendor")
        for candidate in candidates:
            if candidate.is_dir():
                if str(candidate) not in sys.path:
                    sys.path.append(str(candidate))
                logger.info("外挂依赖目录已挂载: %s", candidate)
                return candidate
        logger.info("未找到 vendor/ 目录，OCR 与变化检测将使用内置或降级实现")
        return None

    # ==================== 生命周期 ====================

    def start(self) -> None:
        if not self._enabled or self._running:
            return
        self._running = True
        self._thread = threading.Thread(
            target=self._loop, name="WorkTrace-Screenshot", daemon=True
        )
        self._thread.start()
        logger.info("截图采集线程已启动")

    def stop(self) -> None:
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3)
        self._thread = None
        logger.info("截图采集线程已停止")

    def _loop(self) -> None:
        # 启动后先等一个检查周期，避免开机即截（此时界面可能还没稳定）
        while self._running:
            for _ in range(10):
                if not self._running:
                    return
                time.sleep(1)
            try:
                self._tick()
            except Exception:
                logger.exception("截图采集异常，已跳过本轮")

    # ==================== 采集 ====================

    def _tick(self) -> None:
        if not self._enabled or not self._should_capture():
            return

        ctx = self._get_context()
        if not ctx:
            return
        proc = str(getattr(ctx, "process_name", "") or "").lower()
        if proc in _SKIP_PROCESSES:
            return
        if self._exclude_chat and proc in _CHAT_PROCESSES:
            return

        hwnd = getattr(ctx, "hwnd", None)
        if not hwnd:
            return
        try:
            import win32gui
            hwnd = int(hwnd)
            if not win32gui.IsWindow(hwnd) or win32gui.IsIconic(hwnd):
                return
            left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        except Exception:
            return
        if right - left < 120 or bottom - top < 120:
            return

        key = (proc, hwnd)
        now = time.time()
        is_cad = proc in self._cad_processes
        interval = self._cad_interval if is_cad else self._interval

        with self._lock:
            if now - self._last_capture.get(key, 0) < interval:
                return

        try:
            from PIL import ImageGrab
            image = ImageGrab.grab(bbox=(left, top, right, bottom), all_screens=False)
        except Exception:
            logger.warning("活动窗口截图失败: %s", proc, exc_info=True)
            return
        if image is None:
            return

        # 变化检测：缩略图灰度差
        try:
            import numpy as np
            thumb = np.asarray(
                image.convert("L").resize((160, 90)), dtype=np.int16
            )
        except Exception:
            thumb = None

        with self._lock:
            self._last_capture[key] = now
            prev = self._last_thumbs.get(key)
            changed = prev is None
            if prev is not None and thumb is not None:
                try:
                    diff = float(np.abs(thumb - prev).mean())
                    changed = diff >= self._change_threshold
                except Exception:
                    changed = True
            if changed and thumb is not None:
                self._last_thumbs[key] = thumb

        if not changed:
            logger.debug("画面无变化，跳过落盘: %s", proc)
            return

        self._save(image, proc, str(getattr(ctx, "window_title", "") or ""), is_cad)

    def _save(self, image, proc: str, title: str, is_cad: bool) -> None:
        """落盘截图 + OCR + 可选 CAD AI 概要"""
        now = datetime.now()
        day_dir = self._dir / now.strftime("%Y-%m-%d")
        day_dir.mkdir(parents=True, exist_ok=True)
        clean_proc = "".join(c for c in proc if c.isalnum() or c in "-_")[:32] or "window"
        path = day_dir / f"{now.strftime('%H%M%S')}_{clean_proc}.jpg"

        try:
            # JPEG 而非 PNG：单张从 ~2MB 降到 ~300KB，1GB 上限能覆盖更久
            if image.mode not in ("RGB", "L"):
                image = image.convert("RGB")
            image.save(path, format="JPEG", quality=85, optimize=True)
        except Exception:
            logger.warning("截图保存失败: %s", path, exc_info=True)
            return

        text = ""
        if self._ocr_enabled:
            text = self._ocr_text(image)

        summary = ""
        if is_cad and self._cad_ai_summary and self._on_summary:
            try:
                summary = self._on_summary(image, text) or ""
            except Exception:
                logger.warning("CAD 画面概要生成失败", exc_info=True)

        try:
            from src.storage.models import OcrRecordModel
            self._db.insert_ocr_record(OcrRecordModel(
                timestamp=now.isoformat(timespec="seconds"),
                image_path=str(path),
                process_name=proc,
                window_title=title,
                content=text,
                is_cad=is_cad,
                summary=summary,
            ))
        except Exception:
            logger.warning("OCR 记录入库失败", exc_info=True)

        logger.info(
            "截图已保存: %s (%d 字 OCR%s)",
            path.name, len(text), " / CAD 概要" if summary else "",
        )
        self._cleanup()

    def _ocr_text(self, image) -> str:
        if self._ocr is None:
            try:
                # vendor/ 已在 __init__ 挂载到 sys.path（见 _ensure_vendor_on_path）
                from rapidocr_onnxruntime import RapidOCR
                self._ocr = RapidOCR()
            except Exception:
                logger.warning("RapidOCR 不可用，截图仍会保存但不做 OCR", exc_info=True)
                self._ocr_enabled = False
                return ""
        try:
            import numpy as np
            result, _elapse = self._ocr(np.asarray(image))
        except Exception:
            logger.warning("OCR 识别失败", exc_info=True)
            return ""
        if not result:
            return ""
        lines = []
        for item in result:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                value = str(item[1]).strip()
                if value:
                    lines.append(value)
        return "\n".join(lines)

    # ==================== 手动 / 维护 ====================

    def capture_now(self) -> str | None:
        """立即截一张（忽略间隔与变化检测，但仍遵守隐私门控）"""
        if not self._should_capture():
            return None
        ctx = self._get_context()
        if not ctx:
            return None
        proc = str(getattr(ctx, "process_name", "") or "").lower()
        if proc in _SKIP_PROCESSES:
            return None
        if self._exclude_chat and proc in _CHAT_PROCESSES:
            return None
        try:
            from PIL import ImageGrab
            import win32gui
            hwnd = int(getattr(ctx, "hwnd", 0))
            left, top, right, bottom = win32gui.GetWindowRect(hwnd)
            image = ImageGrab.grab(bbox=(left, top, right, bottom), all_screens=False)
        except Exception:
            return None
        self._save(
            image, proc, str(getattr(ctx, "window_title", "") or ""),
            proc in self._cad_processes,
        )
        return str(self._dir)

    def _cleanup(self) -> None:
        """按 90 天 / 1GB 上限清理旧截图"""
        try:
            cutoff = datetime.now() - timedelta(days=self._retention_days)
            for child in self._dir.iterdir():
                if not child.is_dir():
                    continue
                try:
                    if datetime.strptime(child.name, "%Y-%m-%d") < cutoff:
                        shutil.rmtree(child, ignore_errors=True)
                except ValueError:
                    continue

            files = [p for p in self._dir.rglob("*.jpg") if p.is_file()]
            total = sum(p.stat().st_size for p in files)
            if total <= self._max_bytes:
                return
            files.sort(key=lambda p: p.stat().st_mtime)
            for path in files:
                total -= path.stat().st_size
                try:
                    path.unlink()
                except OSError:
                    continue
                if total <= self._max_bytes * 0.9:
                    break
            logger.info("旧截图已清理，当前占用 %.1f MB", total / 1024 / 1024)
        except Exception:
            logger.warning("截图清理失败", exc_info=True)
