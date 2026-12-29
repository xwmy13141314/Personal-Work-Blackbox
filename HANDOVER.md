# HANDOVER — 职迹 WorkTrace 当前快照

> 新会话第一步：读本文件。当前快照，每次收尾覆盖更新，不堆历史。

## 1. 项目是什么
职迹 WorkTrace：纯本地、隐私优先的个人 AI 工作日志工具。三层采集（键盘含中文 IME + 窗口切换 + 剪贴板）+ 活动窗口截图 → 隐私过滤 → LLM 日报/周报/月报 + 待办闭环 + 报告可视化 + 导出 + 拼音智能识别 + UIA/COM 真实上屏文本 + 本地 OCR/CAD 视觉概要。仓库根（唯一主线）：**`D:\AI 学习\AI coding\职迹\`**（GitHub main + 完整历史）。旧的 `E:\工作\AI CLOUDE\职迹\轻量化键盘记录工具\` 已废弃。

## 2. 当前状态（2026-12-29 核对）

**v5.5.5 已发布（2026-12-29）**：修正右栏录制时长与启动时间口径，exe 重打包并发布 Release（Latest）。本机运行的就是该版。

**本版解决的事**：
- 问题：从早 9 点前开录近 12 小时，右栏「今日时长」只显示 6h21m；「启动时间」显示的是应用重启时刻（如 20:39）而非当天首次采集
- 根因：`get_status().recording_seconds` 原为 `query_app_usage_stats` 的 `active_seconds` 合计（扣空闲与采集中断）；`started_at` 原为进程内 `_recording_started_at`，重启即覆盖
- 方案：新增 `Database.query_today_session_bounds(date)`；`recording_seconds`/`elapsed_seconds` = 今日首条起点 → 当前（运行中）或末条终点（已停止）的墙钟跨度；新增 `active_seconds` 并单独列「有效活跃」；`started_at` 取 DB 今日首次采集，`process_started_at` 仅作悬浮提示
- 版本号 5.5.4 → 5.5.5；**542 项测试通过**（含新增 `tests/test_recording_status.py` 3 项）

**上一版 v5.5.4（2026-12-02）**：修复截图回看「在文件夹中显示」——`explorer /select,路径` 在中文/空格路径下失效，改用 Shell API `SHParseDisplayName` + `SHOpenFolderAndSelectItems`，失败降级 `os.startfile(目录)`。

**v5.5.3（2026-11-28）**：本地 OCR 从「不可用」变为可用——根因是残留半安装 onnxruntime + 新版 `.pyd` 在 Python 3.13 的访问冲突，锁定 `onnxruntime 1.20.1 / numpy 2.2.6 / rapidocr 1.2.3` 装入 `vendor/`（gitignored）；`blackbox.spec` 排除 OCR 依赖（不排会 38MB→94MB），`ScreenshotCapture` 初始化即挂载 vendor；打包版 OCR 实测 869 字；文档索引化。

**v5.5.0~v5.5.2 主线**：活动窗口截图 + 变化检测 + 90天/1GB 保留 + CAD 视觉概要 + 截图回看界面；分类补全 12 类（工程设计/业务平台）+ `custom_rules` 热生效；全链路中文分类 + 空进程名/系统界面虚假活跃治理；剪贴板进日报；UIA 乱码/错位修复；碎片会话合并。

**v5.4.1**：日志统一到 `logs/`（`worktrace.log` 5MB×5、`logs/daily/`、`logs/screenshots/`）+ 单实例守卫 + 开机自启（注册表 Run 项，**会被清理工具周期性删除，需重建**）+ 打包版全局快捷键修复。

**重要约定**：`dist/`、`data/`、`logs/`、`backups/`、`web_frontend/`、`config/config.yaml`、`vendor/`、`.workbuddy/`、`_local_source_backup_*/` 全部 gitignored，禁止上传（含个人隐私与第三方二进制）。实际运行的是 `dist/WorkTrace.exe`（**v5.5.5，38MB，OCR 依赖外挂 `vendor/`**）。

**历史背景**：v5.3.0 的 `.git` 曾严重损坏，v4.4.0~v5.3.0 提交对象永久丢失，最终以一次 `release(v5.3.0)` squash 提交对齐远程 `95d20bee` 后推送。因此 v4.3.2~v5.2.0 无独立提交历史，内容以 CHANGELOG/PRD 为准。

**并行线遗留说明**：本地 v4.5.0 的独立 `insights` 表、`todo_archiver.py`、前端 `InsightView.tsx` 均为**重复实现，已弃用**（v5.3.0 已分别有 `notes` 速记表、`DataExporter.append_todo_archive`、`QuickNoteView`）。源码备份在 `_local_source_backup_20260923/`。

## 3. 版本里程碑

> 详细变更见 `CHANGELOG.md`（顶部有版本索引）。这里只留版本、日期、一句话与提交，避免快照越堆越长。

| 版本 | 日期 | 一句话 | 提交 |
|------|------|--------|------|
| v5.5.5 | 2026-12-29 | 录制时长改墙钟跨度 + 有效活跃 + 今日首次采集 | 本次发布 |
| v5.5.4 | 2026-12-02 | 修复「在文件夹中显示」（explorer /select → Shell API） | `1e1a70c` |
| v5.5.3 | 2026-11-28 | 本地 OCR 可用 + exe 重打包（38MB）+ 文档同步 + Release | `88586f4` |
| v5.5.0~5.5.2 | 2026-11-28 | 截图回看 / 12 类分类 / 全链路中文分类 / 虚假活跃治理 | `d845d23` |
| v5.4.1 | 2026-11-16 | 日志统一 `logs/` + 单实例守卫 + 自启动 + 快捷键修复 | `d845d23` |
| v5.4.0 | 2026-09-23 | 速记标签化 + 洞察收件箱双写 + 旧库搬移 + 拼音词典修复 | `8717680` `1c13c07` |
| v5.3.0 | 2026-09-15 | 输入采集准确性（键盘钩子 C 系列 + UIA/COM B 系列） | `970635f` |
| v5.2.0 | 2026-09-09 | 拼音智能识别 2.0（离线引擎 + AI 增强） | 无独立提交¹ |
| v5.1.0 | 2026-09-08 | AI 周度洞察 + 全局搜索命令面板 | 无独立提交¹ |
| v5.0.0/5.0.1 | 2026-09-07~08 | 驾驶舱 + 速记 + 项目表 | 无独立提交¹ |
| v4.4.0 | 2026-08-14 | 待办删除归档 | `b26a91a2` |
| v4.3.x | 2026-08-11~14 | 安全加固 / 待办看板增强 / UI 换肤 | 已发 Release |

¹ `.git` 曾在 v5.3.0 前严重损坏（`objects/pack` 丢失），v4.3.2~v5.2.0 无独立提交对象，内容以 CHANGELOG/PRD 为准。

**关键设计决策留档**（细节见 `CLAUDE.md`）：
- 采集：键盘钩子用 ctypes `WH_KEYBOARD_LL`（不用 pynput，打包环境会静默回退空实现）；UIA 必须独立子进程（主进程 import comtypes 会毁 WebView2）；WPS 表格走 COM
- 截图/OCR：只截活动窗口 + 变化检测；OCR 依赖外挂 `vendor/`，不打包进 exe
- 分类：12 类 + `custom_rules` 热生效；全链路（活动/搜索/日报/Markdown/待办/REST/截图）统一中文分类
- 报告图表：纯 SVG，不用 ECharts（PDF 打印会丢 Canvas 图）

## 4. 下一步计划
1. **【已完成】v5.5.3 全流程（2026-11-28）**：文档同步 → 重打包（17:43）→ 推送 main（`88586f4`）→ GitHub Release（17:58，Latest）
2. **验证期观察**：跑 v5.5.3 一段时间，重点看 ① 打包版 OCR 连续多张是否稳定（大图内存/耗时）② 变化检测是否漏截或截太频 ③ 分类是否还有未覆盖的应用（补 `classification.custom_rules` 即可热生效）④ `ocr_records` 增长对磁盘的影响（90天/1GB 自动清理是否生效）
3. **维护提醒**：自启 Run 项会被清理类软件整条删除，建议每周看一眼 `Get-Process WorkTrace`；失效时按 `docs/开机自启动方法.txt` 重建
4. 待试用反馈后定后续方向（PRD §2 第三期：生态扩展与国际化）；智谱 API Key 仍待用户更换（当前 401 身份验证失败）
5. 下次发版流程：改版本号 → 前端 `npm run build:desktop` → 关 exe → `pyinstaller --noconfirm blackbox.spec` → 更新 CHANGELOG/README/PRD/HANDOVER → 提交推送 → tag + `gh release create`

## 5. 关键文件 & 环境
- 本轮（v5.5.5）改动：`src/storage/database.py`（`query_today_session_bounds`）、`src/ui/web_api.py`（`get_status` 口径）、`tests/test_recording_status.py`（新增）、前端 `App.tsx`/`pywebview.ts`/`AboutView.tsx`、`pyproject.toml`、CHANGELOG/README/PRD/使用说明/HANDOVER
- v5.5.0~5.5.2 改动：新增 `src/ai/vision_summary.py`、`src/collector/screenshot_capture.py`、`src/processor/{session_merge.py,system_processes.py}`；前端 `ScreenshotsView.tsx`；改 `database.py`/`app_classifier.py`/`session_manager.py`/各 collector 与 report/markdown 链路
- 产物：`web_frontend/`（2026-12-29 重建，版本 5.5.5）；`dist/WorkTrace.exe`（**v5.5.5，38MB**）；`vendor/`（OCR 依赖，340MB，不入库，勿删）
- 技术栈：Python 3.13（ctypes WH_KEYBOARD_LL / pywebview / UIA 子进程 + WPS COM / RapidOCR 可选）+ React18/TS/Vite + SQLite(WAL) + OpenAI 兼容 LLM（默认智谱 GLM）+ 缓存管理员权限下安装的 onnxruntime 1.20.1
- 运行：`python -m src.main --gui`；打包：先关 WorkTrace.exe → `pyinstaller --noconfirm blackbox.spec`；前端：`cd 界面优化/优化图设计为macOS风格 && npm run build:desktop`（→ `web_frontend/`）
- 数据库（唯一）：`data/blackbox.db`（项目根）；运行日志 `logs/worktrace.log`；截图 `logs/screenshots/`
- 测试：`python -m pytest -q`（**542 passed**，v5.5.5 基线；沙箱内加 `-p no:cacheprovider` + `PYTHONDONTWRITEBYTECODE=1`）

## 6. 已知的坑 & 注意事项
- **OCR 依赖版本（v5.5.3）**：onnxruntime 1.32.0 + numpy 2.5.4 在 Python 3.13 下加载 `.pyd` 会 `0xC0000005` 崩溃；必须锁 `1.20.1 / 2.2.6 / rapidocr 1.2.3`，装到 `vendor/`（gitignored）。冻结 exe 里 `__file__` 指向 `_MEI` 临时目录，vendor 路径必须用 `settings._app_root` 解析
- **`explorer /select,路径` 不可靠**（v5.5.4 踩过）：explorer 用非标准参数解析，路径含中文/空格时 `/select` 会失效、实际打开「文档」；且 `subprocess.run([...])` 会把整个 `/select,path` 包进引号，更糟。用 `SHOpenFolderAndSelectItems`（`web_api._reveal_with_shell`），失败降级 `os.startfile(目录)`
- **开机自启 Run 项会被周期性删**：`HKCU\...\Run\WorkTrace` 约每 1~2 周被清理工具整条删除（11-16 写入、11-23/11-28 两次消失）。重建见 `docs/开机自启动方法.txt`；不要把 exe 本体放进启动文件夹（会双库分叉）
- **git 仓库位置**：仓库根 = `D:\AI 学习\AI coding\职迹\`，`.git` 在此；旧 `E:\...\轻量化键盘记录工具\` 已废弃
- **`.git` 仓库损坏状态（2026-09-21 发现）**：`objects/pack/` 只有 `.idx` 无 `.pack`（对象丢失）、`refs/` 缺失（已重建 refs/heads/main → `b26a91a2`）。必须 fetch origin 恢复对象；沙箱禁止写 `.git/objects/pack`，git 写操作只能在非 TRAE 终端
- **UIA 必须子进程**：主进程 import comtypes 会毁掉 pywebview WebView2 窗口（白屏）；`--uia-worker` 参数须在 GUI 初始化前分流；打包版子进程复用 exe（`WorkTrace.exe --uia-worker`），`_ensure_stdout` 处理 GUI 子系统 stdout=None
- **WPS 表格走 COM**：et.exe 单元格文本不通过 UIA 暴露；按进程列出多候选 COM 类 + duck typing（ActiveCell=表格 / Selection=文档），不能按进程名判断类型
- **bat 必须 CRLF**：LF 换行符导致 cmd 解析 if 块中止（v5.2.0 踩过，全部 bat 已转 CRLF，新增 bat 也要转）
- **改中文内容文件一律用 Edit 工具**：PS 5.1 `Get-Content` 无 `-Encoding utf8` 会把无 BOM UTF-8 读成 ANSI 导致 mojibake（v4.3.2 踩过）
- 新列索引别放 SCHEMA_SQL（旧库 executescript 报 no such column）；delete_todo 必须传 deleted_at；归档文件 append-only
- UI 字体缩放用 zoom 不用 rem；`--wt-*` token 是唯一样式真源；别用 ECharts 做报告图（PDF 丢图）
- `_tasks` 不加超时（多 provider 降级串行可能 ~27min）；测试连接用 max_tokens=1
- Windows 中文路径删除用 PowerShell / bash `rm`，别用 node fs；打包前先关 WorkTrace.exe（WinError 5）
- PowerShell 跑 native exe 的 stderr 会被包成 NativeCommandError，看 exit code + 产物即可
- 新 DB 表走 SCHEMA_SQL，新字段走 _migrate_schema；长时 LLM 操作用 task_id + 轮询
- `v4.3_看板演示.html` 不入库（约定）；tag 注意 `v4.3` 不是 `v4.3.0`

## 7. 如何续上
1. 读本文件 + `CLAUDE.md`
2. **当前状态**：v5.5.5 已发布——代码已推送 main，GitHub Release 标记 **Latest**（tag `v5.5.5`）；本机运行的就是该版 exe
3. 验证路径：启动 `dist\WorkTrace.exe` → 右栏核对「今日时长 / 有效活跃 / 启动时间」→ 侧栏「截图回看」查截图/画面文字/CAD 概要 → 「统计」按中文分类 → 报告页「洞察」(AI 周度洞察) → 速记标签与收件箱
4. 确认基线：`python -m pytest -q`（应 **542 passed / 0 failed**）
5. 发版流程：`git tag -a vX.Y.Z -m "..."` → `git push origin vX.Y.Z` → `gh release create vX.Y.Z dist/WorkTrace.exe --title ... --notes-file ...`（先 `pyinstaller --noconfirm blackbox.spec` 重打包）
6. 采集链路相关改 `src/collector/` + `src/main.py`；截图/OCR 改 `screenshot_capture.py` + `vendor/`；分类改 `app_classifier.py` + `config.yaml:classification.custom_rules`；前端改 `界面优化/.../src/app/`；UI 配色只动 `theme.css`
7. ⚠️ 推送凭据：无 tty 时用 `git -c credential.helper= -c credential.helper="!gh auth git-credential" push origin main`（`gh` 需在 PATH；本机绝对路径已省略）
8. ⚠️ 数据位置：exe 在项目内 `dist/` 时数据落在**项目根** `data/`；旧的 `dist/dist/` 已停用，别再启动以免「双库」分叉
9. ⚠️ 隐私红线：提交前务必 `git status --short` 核对，确认无 `data/`/`logs/`/`config/config.yaml`/`vendor/`/`backups/` 及任何真实 API Key
