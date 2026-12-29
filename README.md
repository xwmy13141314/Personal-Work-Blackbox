# 职迹 WorkTrace

> 让每一分努力都有迹可循 · 您的私有工作黑盒
> 隐私优先的个人 AI 工作日志 · 本地存储 · 开源可审计

轻量化个人工作日志采集与 AI 报告工具。采集输入活动 + 窗口上下文 + 剪贴板，通过 LLM 自动生成日报 / 周报 / 月报。

**纯本地运行（Local Only）· 不联网、不上传、数据只存本机。**

## 文档导航

| 文档 | 内容 | 什么时候看 |
|------|------|-----------|
| [README.md](README.md) | 项目概览、快速开始、配置、打包 | 第一次接触 |
| [docs/使用说明.md](docs/使用说明.md) | 逐视图操作手册、快捷键、数据位置、开机自启 | 日常使用 |
| [docs/PRD_WorkTrace_v4.md](docs/PRD_WorkTrace_v4.md) | 产品定位、系统架构、功能规格、性能/安全指标、版本历史 | 改需求 / 做规划 |
| [CHANGELOG.md](CHANGELOG.md) | 逐版本变更明细（顶部有版本索引） | 查某版本改了什么 |
| [HANDOVER.md](HANDOVER.md) | **当前状态快照**：版本、环境、下一步、已知的坑 | 新会话 / 接手 |
| [CLAUDE.md](CLAUDE.md) | 稳定技术决策与约定（给 AI 协作使用） | 改代码前 |
| [docs/开机自启动方法.txt](docs/开机自启动方法.txt) | 自启动的查看 / 重建 / 撤销命令 | 自启动失效时 |

> 版本下载：[GitHub Releases](https://github.com/xwmy13141314/Personal-Work-Blackbox/releases) · 最新 **v5.5.5**（2026-12-29）

---

## 特性

- **三层采集**：输入活动 + 窗口切换 + 剪贴板；右栏同时显示「今日时长」（墙钟跨度，跨重启不重置）与「有效活跃」（扣除空闲/中断），启动时间取当日首次采集
- **AI 报告**：日报 / 周报 / 月报，支持任意 OpenAI 兼容模型（智谱 GLM、阿里通义、DeepSeek、Kimi、OpenAI、自定义）
- **AI 周度洞察**：报告页「洞察」tab，对比本周 vs 上周活动数据（小时分布 / 每日时长 / 分类占比）生成最佳时段 / 风险信号 / 周环比 / 目标节奏四类洞察卡片；LLM 不可用时自动降级本地统计规则
- **Web GUI**：macOS 风格三栏界面（pywebview + React），Windows 原生窗口
- **九视图导航**：驾驶舱 / 速记 / 报告 / 统计 / 活动 / 截图回看 / 待办 / 设置 / 关于（工作台 / 记录与报告 / 系统 三组）
- **常驻日历**：标记有采集（蓝点）与有日报（底色）的日期，周 / 月切换
- **全局搜索（Ctrl+K）**：任意界面唤起命令面板，跨报告 / 待办 / 速记 / 输入记录四类检索，点击结果直达对应模块；活动页支持按日期 / 应用定位历史输入
- **应用分类**：12 类自动分类（开发/浏览器/通讯/办公/设计/娱乐/系统/数据库/AI/工程设计/业务平台/其他），含分类统计；`classification.custom_rules` 改完即时生效，无需重启
- **活动窗口截图 + 截图回看**（v5.5.0）：全局每 30 分钟一张、CAD/Creo 每 10 分钟一张，只截活动窗口、画面无变化不落盘；隐私模式 / 黑名单 / 聊天窗口 / 锁屏界面自动跳过；JPEG 存 `logs/screenshots/`，保留 90 天且 1GB 上限；侧栏「截图回看」按日期浏览缩略图 + 画面文字 + CAD 概要，可即时截一张
- **CAD 视觉概要**（v5.5.0）：CAD/Creo 画面变化时才调 GLM 视觉模型，只写一句「在做什么」，不还原画图细节
- **本地 OCR**（v5.5.3，可选增强）：截图自动做本地文字识别（RapidOCR / onnxruntime CPU 推理，零 API 成本、不联网），识别文本进截图回看与工作日志；未安装依赖时自动降级，其余功能不受影响。见下方「可选：启用本地 OCR」
- **专注模式**：娱乐应用检测提醒 + 专注会话 + 每日效率目标
- **待办看板**：AI 从报告自动提取待办，三列看板（@dnd-kit 拖拽）+ 进度跟踪 + AI 推进建议 + 逾期顺延 + toast 提醒；支持「按状态 / 按来源」多维视图
- **数据导出**：活动数据 CSV / JSON 导出 + 待办列表 CSV 导出（UTF-8 BOM，Excel 兼容）
- **报告导出**：日报/周报/月报一键导出为 macOS 风格单文件 HTML（内联 CSS/SVG，可离线、可微信/邮件直发），浏览器 Ctrl+P 直接转 PDF
- **时间分布可视化**：LLM 从报告提取时间分布，纯 SVG 环形图渲染，导出 HTML 与 app 内统一呈现
- **REST API**：本地 HTTP 接口（127.0.0.1:19527），供第三方工具集成
- **键盘捕获引擎**：ctypes 直接调用 Windows API（WH_KEYBOARD_LL），专用线程 + 独立消息泵，不依赖第三方库，支持 PyInstaller 打包环境
- **IME 中文捕获**：智能识别中文输入法组合文本，记录汉字而非拼音；数字键选字（候选 0-9）同样触发上屏捕获
- **真实上屏文本采集**（v5.3.0）：提交入库前用 **UIA 快照**（独立子进程，Value/Text/MSAA 三路读取焦点控件、基线差分新增内容）与 **WPS/Office COM**（ActiveCell / Selection 单元格级读取，覆盖 WPS 表格这类 UIA 读不到的控件）替换键盘文本——记录的是**真实上屏内容**而非键盘逆推；隐私模式/黑名单自动跳过，`accurate_mode` 可一键回退纯键盘链路
- **拼音智能识别 2.0**：IME 未捕获的拼音记录，活动页一键转换汉字——离线分层引擎（Pinyin2Hanzi：DAG 词库 → HMM 维特比 → 单字映射兜底，纯本地，**部分转换**：能识别的音节块转汉字、简拼等识别不了的保留原文）+ 可选「AI 增强」（LLM 批量重识别，支持简拼/混拼还原，效果最准，结果带 Sparkles 高亮标识）；转换仅在展示层，原始数据不变；残缺拼音低置信度自动保留原文不硬转
- **速记标签与洞察收件箱**（v5.4.0）：速记支持标签（标签云 + 点选筛选 + 搜索命中标签）；可配置「洞察收件箱」目录，速记保存时**双写**——既入本地数据库，又落盘为带 frontmatter 的 Markdown，直接喂给「每日洞察」类 AI 蒸馏工作流；全局快捷键 **Ctrl+Alt+I** 任意界面呼出速记
- **隐私保护**：首次启动告知弹窗 + 三层过滤 + 一键隐私模式 + 可选数据库加密（SQLCipher）
- **国产模型友好**：设置页下拉预设，填 Key 即用

## 界面预览

**活动明细** — 按日期浏览会话，应用自动分类 + 使用时长 + 输入文本片段；左栏搜索框可跨日期全文检索历史输入

![活动明细](docs/screenshots/activity.jpg)

**待办跟进** — AI 从报告自动提取待办（状态 / 优先级 / 来源），支持一键导出 CSV（UTF-8 BOM，Excel 中文不乱码）

![待办跟进](docs/screenshots/todo.jpg)

**时间分布环形图** — LLM 从报告文字提取各类工作占比，纯 SVG 渲染（无 JS 依赖），app 内与导出 HTML 共用同一处生成

![时间分布环形图](docs/screenshots/timedist-donut.svg)

**关于** — 版本信息 + 隐私承诺（本地存储 / 三层过滤 / 开源可审计 / 可选数据库加密）+ 联系方式

![关于](docs/screenshots/about.jpg)

## 快速开始

### 方式一：下载打包版（推荐）

从 [GitHub Releases](https://github.com/xwmy13141314/Personal-Work-Blackbox/releases/latest) 下载 `WorkTrace.exe`，双击运行（无需 Python 环境，Windows x64）。

### 方式二：源码运行

```bash
pip install -r requirements.txt
python -m src.main            # Web GUI（默认）
python -m src.main --gui-tk   # tkinter 旧 GUI（回退）
python -m src.main --no-tray  # 命令行模式
```

或双击 `启动.bat`（自动检查依赖并启动）。

### 配置 API Key（推荐环境变量）

为避免密钥明文落盘，推荐通过**环境变量**提供 AI 提供商的 API Key（环境变量优先级高于 `config.yaml`，加载时自动覆盖）。命名规则为 `{PROVIDER}_API_KEY`（大写），例如 `GLM_API_KEY`、`DEEPSEEK_API_KEY`、`OPENAI_API_KEY`、`OLLAMA_API_KEY`。

Windows 持久化设置（PowerShell，重启后仍生效）：

```powershell
[Environment]::SetEnvironmentVariable("GLM_API_KEY", "你的真实密钥", "User")
```

也可以在「设置」页 GUI 表单中填写 API Key 后点「保存」（写入 `config.yaml`，重启生效）。

> `config/config.yaml` 中的 `api_key` 字段默认为占位符 `"your-api-key-here"`，未配置环境变量且未在 GUI 填写时 AI 报告功能不可用。

### 可选：启用本地 OCR（截图文字识别）

截图回看的「画面文字」由本地 OCR 提供，**完全离线、零 API 成本**。依赖不打包进 exe（保持体积轻量），按需装到项目根的 `vendor/` 即可：

```bash
# 在项目根目录执行（Python 3.11+，需能 pip 联网下载）
pip install --target vendor "onnxruntime==1.20.1" "numpy==2.2.6" "rapidocr_onnxruntime==1.2.3"
```

- 装好后**重启应用生效**：启动时自动把 `vendor/` 挂到 `sys.path`（截图与变化检测共用），之后截图自动做 OCR；未安装则自动降级为「只存图、不识别」，截图/变化检测/CAD 概要/回看界面照常工作
- **版本必须锁定**：`onnxruntime 1.32.0` + `numpy 2.5.4` 在 Python 3.13 下加载原生 `.pyd` 会触发访问冲突崩溃（`0xC0000005`），已验证的可用组合是 `1.20.1 / 2.2.6 / 1.2.3`
- `vendor/` 约 340MB 第三方二进制，已加入 `.gitignore`，**不会上传 GitHub**
- 可在 `config.yaml` 的 `screenshot.ocr_enabled` 关掉 OCR（仅影响画面文字，不影响截图本身）

## 界面（三栏）

| 栏 | 内容 |
|----|------|
| 左栏 | 分组导航（工作台：驾驶舱 / 速记 · 记录与报告：报告 / 统计 / 活动 / 截图回看 / 待办 · 系统：设置 / 关于）+ 搜索框 + Logo |
| 中栏 | 当前视图内容 |
| 右栏 | 录制控制（启动 / 暂停 / 停止 / 隐私）+ 状态 + 日历 |

### 报告视图
日 / 周 / 月报 + 洞察四 tab 切换，日期导航，点「生成报告」由 LLM 生成（Markdown 渲染）；「洞察」tab 一键生成 AI 周度洞察（LLM 优先，本地统计兜底，结果缓存至 `data/insights/`）。录制中生成日报会自动包含当前会话内容。任意界面 `Ctrl+K` 唤起全局搜索命令面板。

### 统计视图
应用使用时长排行（今日 / 本周 / 本月），默认按中文分类展示，可切「按应用」看进程名；条形图 + 总活跃时长。已排除锁屏 / 空进程名等无效会话，统计口径与活动明细一致。

### 活动明细
按日期浏览会话列表（各应用 + 时长），点开看输入文本片段；左栏搜索框输入关键词，跨日期全文检索历史输入。

### 设置视图
- **AI 配置表单**：选提供商预设 → 填 API Key → 测试连接 → 保存（写入 config.yaml，重启生效）
- 数据目录（打开本地数据文件夹）
- 关于

## 配置

`config/config.yaml`（也可在「设置」页 GUI 编辑，保存后重启生效）。API Key 推荐通过环境变量提供，下例中的 `api_key` 仅为占位符。

```yaml
ai:
  default_provider: glm
  # api_key 为占位符；真实密钥请用环境变量 GLM_API_KEY 覆盖，避免明文落盘
  glm:
    api_key: "your-api-key-here"
    model: "glm-4.5-flash"
    base_url: "https://open.bigmodel.cn/api/paas/v4"

privacy:
  app_blacklist: [1password.exe, keepass.exe, ...]   # 这些应用不记录
  privacy_mode_duration: 30                            # 隐私模式时长（分钟）

collection:
  keyboard_enabled: true
  clipboard_enabled: true
  idle_threshold: 300                                  # 空闲阈值（秒）
```

支持的 AI 提供商均为 OpenAI 兼容协议，新增厂商只需在 `PROVIDER_PRESETS`（前端）加一条 + config 加字段。

### 应用分类

自动将应用会话归类到 10 个预设分类，支持自定义正则规则扩展。

### 专注模式

娱乐应用使用超 5 分钟自动提醒，可设定每日工作目标（默认 8 小时）。

### REST API（可选）

在 `config.yaml` 中启用本地 HTTP API：

```yaml
rest_api:
  enabled: false        # 默认关闭
  port: 19527           # 默认端口
  host: 127.0.0.1       # 仅本地访问
```

启用后访问 `http://127.0.0.1:19527/api/status` 获取数据。

## 隐私保护

四层架构：

1. **首次启动告知**（首次）：隐私告知弹窗，说明采集内容与数据存储方式，用户同意后开始采集
2. **应用黑名单**（自动）：密码管理器等窗口前台时完全不记录
3. **内容脱敏**（自动）：身份证 / 银行卡 / 手机号 / 邮箱 / JWT / API Key / IPv4 → `[FILTERED_*]`
4. **隐私模式**（手动）：右栏按钮一键开关，开启期间全部停录（30 分钟自动恢复或随时点关）

### 数据库加密（可选）

启用 SQLCipher 加密，数据文件无法被第三方工具直接读取：

```bash
pip install sqlcipher3-binary
# 在 config.yaml 中设置：
# storage:
#   encryption_enabled: true
# 设置环境变量：
set WORKTRACE_DB_KEY=你的加密密钥
```

所有数据仅存本机 `data/blackbox.db`，不联网上传。

## 数据

- `data/blackbox.db` — SQLite 主库（sessions / text_segments / clipboard_records / window_events / ocr_records / daily_reports / period_reports / todos）
- `logs/daily/` — 每日 Markdown 导出 + AI 报告（`logs/worktrace.log` 为运行日志，`logs/archive/` 存历史运行日志）
- `logs/screenshots/YYYY-MM-DD/` — 活动窗口截图（JPEG，保留 90 天且总量 ≤1GB）
- `data/backup_历史库_*/` — 历史库归档（永不删）
- `vendor/` — 可选本地 OCR 依赖（约 340MB，`.gitignore` 排除，不入库；安装方法见上）

> **打包版与源码版共用同一数据库**：`get_app_root` 智能检测——开发者双击 `dist/WorkTrace.exe`（项目内）与 `python -m src.main` 都读写项目根 `data/blackbox.db`；外部用户下载 exe 到任意目录时数据就近放 exe 同级 `data/`。

## 打包

```bash
# 1. 构建前端
cd 界面优化/优化图设计为macOS风格
npm install
npm run build:desktop      # 输出到项目根 web_frontend/

# 2. 打包 exe
cd ../..
pyinstaller --noconfirm blackbox.spec
# 产物：dist/WorkTrace.exe（含 ∞ 图标）
```

重新打包需先关闭运行中的 `WorkTrace.exe`（Windows 文件锁）。

## 项目结构

```text
src/
├── main.py              # 主入口 / BlackboxEngine
├── collector/           # 输入 / 窗口 / 剪贴板 / 空闲 / 截图采集
│   ├── keyboard_hook.py # 键盘捕获引擎（ctypes WH_KEYBOARD_LL + 专用线程消息泵）
│   ├── screenshot_capture.py # 活动窗口截图 + 变化检测 + 本地 OCR（可选 vendor/）
│   ├── uia_worker.py    # UIA 真实上屏文本采集（独立子进程）
│   └── wps_com.py       # WPS/Office COM 单元格级读取
├── processor/           # 输入缓冲 / 隐私过滤 / 会话管理
│   ├── input_buffer.py  # 含 IME 文本处理 + 智能去重
│   ├── privacy_filter.py
│   ├── session_manager.py
│   ├── session_merge.py # 展示层碎片会话合并（只读，不改库）
│   ├── system_processes.py # 系统/自身进程跳过名单（截图与会话共用）
│   ├── app_classifier.py # 应用自动分类（12 类 + 自定义规则热生效）
│   ├── focus_mode.py    # 专注模式管理器
│   └── pinyin_converter.py # 拼音转汉字分层引擎（DAG→HMM→单字映射）
├── libs/Pinyin2Hanzi/   # 内置拼音转换引擎（vendored, MIT, 数据 gzip 5.8MB）
├── storage/             # SQLite + Markdown 导出
│   ├── database.py      # 含 SQLCipher 加密支持
│   ├── models.py
│   └── data_exporter.py # CSV/JSON 数据导出
├── ai/                  # LLM 客户端 / 提示词 / 报告生成 / CAD 视觉概要
│   └── vision_summary.py # CAD/Creo 截图视觉概要（glm-4v-flash）
├── ui/                  # web_ui / web_api / rest_api
│   ├── web_ui.py        # pywebview 窗口 + 自动启动采集
│   ├── web_api.py       # JS 桥接 API
│   ├── rest_api.py      # 本地 REST API 服务器
│   └── notification.py  # 系统通知
└── config/              # 配置管理
界面优化/优化图设计为macOS风格/   # React 前端源码
├── src/app/components/  # Sidebar / Dashboard / StatsView / ActivityView / ScreenshotsView / SettingsView / AboutView / PrivacyConsent
├── src/app/lib/utils.tsx # 共享工具与组件
├── src/styles/theme.css  # CSS 变量主题
web_frontend/                    # 前端构建产物（打包输入，gitignored）
config/                          # 配置文件（config.yaml 含隐私，gitignored）
data/                            # 数据库 + 导出（gitignored）
logs/                            # 运行日志 + 每日工作日志 + 截图（gitignored）
vendor/                          # 可选本地 OCR 依赖（gitignored，不上传）
.github/workflows/               # CI 流水线
```

## 更新日志

详见 `CHANGELOG.md`。

### v5.5.5 (2026-12-29) — 录制时长口径修正
- 右栏「今日时长」改为**今日墙钟录制跨度**（今日首次采集 → 当前/末次采集终点），跨应用重启不重置；此前显示的是扣除空闲与采集中断后的活跃合计，导致「录了近 12 小时只显示 6h21m」的误读
- 新增「有效活跃」一行单独显示实际活跃时长；「启动时间」改为今日首次采集时间（来自数据库），本次进程启动时间放入悬浮提示
- 新增 3 项状态口径测试，全量 542 项通过

### v5.5.4 (2026-12-02) — 修复「在文件夹中显示」打开错误位置
- 截图回看的「在文件夹中显示」原来用 `explorer /select,路径`，引号位置不对导致 `/select` 失效——路径含中文/空格时实际打开的是「文档」文件夹，看不到图片
- 改用 Windows Shell API `SHOpenFolderAndSelectItems`，正确打开截图目录并选中文件；文件已被清理时给出明确提示，API 失败时降级为打开所在目录

### v5.5.3 (2026-11-28) — 本地 OCR 遗留项解决 + 重打包 + 文档同步
- **截图 OCR 可用**：定位并解决此前的安装/崩溃问题——残留半安装 onnxruntime、以及 onnxruntime 1.32.0 + numpy 2.5.4 在 Python 3.13 下的 `.pyd` 访问冲突；锁定可用组合 `onnxruntime 1.20.1 / numpy 2.2.6 / rapidocr 1.2.3`，装入项目根 `vendor/`（不入库）。修复冻结 exe 下的 vendor 路径解析
- **exe 重打包**：`blackbox.spec` 显式排除 OCR 依赖（否则体积从 38MB 涨到 94MB，且可能与 vendor 冲突）；`ScreenshotCapture` 初始化即挂载 vendor（变化检测同样依赖 numpy）。打包版实测 OCR 869 字，旧版为 0 字
- **已发布 GitHub Release**（Latest）：https://github.com/xwmy13141314/Personal-Work-Blackbox/releases/tag/v5.5.3

### v5.5.2 (2026-11-28) — 全链路分类核对 + 虚假活跃治理
- 活动明细、全文搜索、日报/周报/月报 Prompt、Markdown 日志、待办建议、REST API、截图回看全部改用中文分类
- 空进程名（锁屏）与系统界面进程从源头阻断建会话；`VALID_SESSION_SQL` 统一 6 处统计口径
- 分类规则补齐（记事本 / 播放器 / cc-switch 等），回填 257 条历史记录

### v5.5.1 (2026-11-28) — 统计页按中文分类
- 统计页此前仍按 `process_name` 分组，现在默认按中文分类，可切「按分类 / 按应用」
- 排除空进程名会话，历史分类回填 14630 条

### v5.5.0 (2026-11-28) — 截图回看 + 分类补全 + 采集准确性
- **活动窗口截图**：全局 30 分钟 / CAD 10 分钟，只截活动窗口；缩略图灰度变化检测，无变化不落盘；JPEG 存 `logs/screenshots/`，90 天 / 1GB 上限；隐私模式、黑名单、聊天窗口、系统界面自动跳过；侧栏新增「截图回看」视图
- **CAD 视觉概要**：CAD/Creo 画面变化时调用视觉模型生成一句「在做什么」（可选）
- **分类扩到 12 类**：新增「工程设计」「业务平台」；`classification.custom_rules` 热生效
- **采集准确性**：UIA 中文乱码 / 文本错位修复（差分只取真实新增）；碎片会话自动合并；剪贴板全文进日报

### v5.4.1 (2026-11-16) — 日志统一 + 单实例 + 自启动
- 所有日志收敛到 `logs/`（运行日志 `worktrace.log` 5MB×5 轮转、每日 `logs/daily/`、截图 `logs/screenshots/`）
- 单实例守卫（命名互斥量），重复启动不双开、不双写库
- 开机自启（注册表 Run 项）+ 打包版全局快捷键修复（pynput `ToUnicodeEx` 签名冲突）

### v5.4.0 (2026-09-23) — 速记标签化 + 洞察收件箱双写

- **速记标签**：`notes` 增加 `tags`；标签输入（自动去重归一）、卡片标签 chip、**标签云**（按次数排序）、**点标签精确筛选**（`竞品` 不误中 `竞品分析`）；搜索同时命中内容与标签
- **洞察收件箱双写**：速记保存时同步落盘 Markdown（`type/created/tags/source` frontmatter）到可配置目录，供「每日洞察」AI 蒸馏流程增量消费；留空 = 仅入库；面板显示连通性 / 可写性 / 待处理文件数，保存后**热生效**无需重启
- **速记页四指标**：今日 / 本周（周一为始）/ 累计 / 置顶
- **全局快捷键 Ctrl+Alt+I**：任意界面呼出速记；Web UI 模式下 `Ctrl+Alt+P/R/N/I` 全部可用
- **修复上游仓库缺陷**：拼音 HMM/DAG 词典被 `.gitignore` 的 `data/` 规则误排除导致新克隆仓库拼音识别退化（8 个用例失败），已补回 6 个词典文件（5.9MB，vendored · MIT）并加忽略例外
- **旧库无损升级**：启动时自动把旧 `insights` 表（v4.5 并行开发线的速记）搬移到 `notes`（幂等、只搬一次、原表保留），老用户升级后历史速记不丢
- 测试基线 539 passed（本机全量、0 failed）

### v4.4.0 (2026-08-14) — 待办删除归档

- **删除不再丢数据**：待办改为软删除（`deleted_at` 时间戳），主界面不显示但记录保留，随时可找回
- **文件归档双保险**：删除时同步追加 `data/exports/todo_archive_YYYY-MM.md`（按月人读表格）+ `todo_archive.jsonl`（全字段机读），append-only 永不回改
- **归档视图**（待办 → 视图 → 归档）：浏览已删待办、关键词搜索（标题/备注）、分页加载
- **一键恢复**：回看板原位置（sort_order 保留）；**彻底删除**：两步确认后真删（归档文件历史仍保留）
- 看板/统计/导出/AI 提取去重口径全部排除已删待办；测试基线 364 passed

### v4.3.2 (2026-08-14) — UI 换肤

- **视觉方案落地**（依据 `职迹UI优化效果图` 设计稿）：品牌色 `#0071e3`→`#2563eb`、背景 `#f3f4f6`、Inter 字体栈，`theme.css` token 全量更新（各视图自动跟随）
- **日报页**：工具条实色白底（日/周/月分段器、HTML/PDF 描边按钮、生成报告按钮）；右侧栏 320px 实色白卡
- **设置页**：实色白卡 + provider 方形描边 chip（标签「智谱 GLM」等）、输入框 focus 双环、内容限宽
- **字体大小默认「中」**（原默认「小」），小/中/大三档切换不变（即时生效 + 记忆）
- **导航**：删除「待办」的「新」徽标；左导航保留原浅色毛玻璃配色（宽 240px）
- 版本号统一为 4.3.2；测试基线 353 passed

### v4.3.1 (2026-08-13) — 安全加固

- **密钥隔离**：API Key 改由环境变量 / `config/.secrets.yaml`（已 gitignore）提供，`config.yaml` 仅保留占位符；`save_api_config` 重写（model/base_url→config.yaml，api_key→.secrets.yaml）
- **隐私过滤增强**：`sk-` 正则升级（支持 sk-proj-/下划线/连字符）；剪贴板密码关键词检测生效（filter_clipboard 加 context）
- **应用黑名单扩充至 17 个**：新增银行 / 钱包 / 密码管理器类应用
- **运行时健壮性**：键盘钩子线程看门狗（崩溃自恢复）+ session 写入 3 次重试
- **待办排序**：看板列内叠加优先级排序（urgent > high > normal > low）
- **死代码清理**：移除 `personal_recorder` 死模块（38 文件，约 2857 行）
- 版本号前后端统一为 4.3.1；测试基线 353 passed

### v4.3.0 (2026-08-11) — 待办看板增强 + 双库根治

- **双库根治**：`get_app_root` 智能检测——开发者 exe（项目内 `dist/`）与 python 共用项目根唯一库；外部用户 exe 数据就近放 exe 旁。历史双库（`dist/data` vs 项目根 `data/`）已合并
- **待办看板**（P1-P4）：三列拖拽看板 + 进度跟踪 + AI 推进建议 + 融合工作实况环形图 + 逾期顺延 + toast 提醒 + 多维视图（按状态 / 按来源）
- 待办 JSON 导入导出（后端保留）；测试基线 353 passed

### v4.2.0 (2026-08-08) — 报告可视化 + 导出能力

- **报告导出**：日报/周报/月报导出为 macOS 风格单文件 HTML（卡片化 + 时间分布环形图，内联 CSS/SVG 无外部依赖）；内置 `@media print`，浏览器 Ctrl+P 直接转 PDF
- **待办导出**：待办列表导出 CSV（UTF-8 BOM，Excel 中文不乱码），状态/优先级中文映射
- **时间分布环形图**：LLM 从报告提取分类占比（复用 todo_extractor 模式）+ 纯 SVG 渲染，导出 HTML 与 app 内共用一处生成
- 新增 `src/storage/report_exporter.py`、`src/ai/timedist_extractor.py`；测试基线 292 passed

**打包与发布（2026-08-08）：**
- **windowed exe**：`console=False` + 子进程 `CREATE_NO_WINDOW`，双击运行不再弹出终端黑窗；Toast 通知不再闪窗
- **关于页修正**：联系邮箱更正为 `xwmy1314@gmail.com`；前后端版本号统一为 4.2.0（前端 `APP_VERSION` / 后端 `/ping` 返回值）
- **.gitignore 加固**：补充 `.env` / `.env.*` 规则，防止密钥文件误上传
- 已发布至 [GitHub Release v4.2.0](https://github.com/xwmy13141314/Personal-Work-Blackbox/releases/tag/v4.2.0)（含 `WorkTrace.exe`）

### v4.1.0 (2026-07-08) — 键盘捕获引擎重构 + 关于页面

#### 键盘捕获引擎彻底重构
- 抛弃 pynput.Listener，改用 ctypes 直接调用 Windows API（WH_KEYBOARD_LL）
- 专用线程 + 独立消息泵（GetMessageW 循环），不依赖 pywebview 主线程
- 64 位类型修复：LRESULT/WPARAM/LPARAM 使用 c_ssize_t/c_size_t
- 虚拟键码→字符：硬编码映射 + MapVirtualKeyW，不依赖 GetKeyboardState
- IME 中文捕获：WH_GETMESSAGE 钩子 + 主动轮询 ImmGetCompositionStringW
- 钩子生命周期：stop() 不卸载钩子，仅设暂停标志；shutdown() 才卸载
- 全链路诊断日志：首次按键/字符转换/文本提交/会话持久化

#### 新增「关于」页面
- 五视图导航：报告 / 统计 / 活动 / 设置 / 关于
- 版本信息 + 隐私承诺 + 联系方式（邮箱 + GitHub）

#### 其他改进
- 自动启动采集（3秒延迟，pywebview 窗口加载后）
- 竞态条件修复：_on_closing 与 _auto_start 线程协调
- markdown_exporter zlib.error 修复
- 测试适配：244 passed

### v4.0.0 (2026-07-06) — 品牌重定位 + 发布红线 + 功能增强

#### 第一期：发布前红线
- 品牌重定位：去除旧措辞，改为"活动追踪"
- 首次启动隐私告知弹窗
- 数据库加密支持（SQLCipher）
- IME 中文输入法组合文本捕获
- 前端组件拆分 + CSS 变量统一
- 依赖清理（46→11 个前端依赖）
- 核心引擎集成测试（16 个新测试）

#### 第二期：功能增强
- 自动应用分类系统（10 类预设规则）
- 数据导出（CSV/JSON）+ 本地 REST API
- 专注模式与提醒系统
- CI 测试流水线（GitHub Actions）
- personal_recorder 模块隔离
- 打包体积优化

### v3.2.0 (2026-07-06) — 安全加固与线程安全

#### 安全
- API Key 支持环境变量加载（GLM_API_KEY / DEEPSEEK_API_KEY 等），避免明文存储
- 清理 config.yaml 中的明文密钥，改用占位符
- 隐私过滤正则大幅补全：新增 JWT Token、API Key (sk-xxx)、IPv4 地址、PEM 私钥、URL 内嵌凭据
- 银行卡正则支持 16-19 位
- NUMBER_PATTERN 阈值从 6 位提高到 8 位，减少误杀
- 自定义正则编译容错（单条非法不影响其余）

#### 线程安全（P0 修复）
- Database：所有读写操作加 threading.Lock 保护，消除多线程 commit/rollback 互相干扰
- InputBuffer：所有缓冲区操作加锁，消除键盘线程与窗口线程的竞态
- SessionManager：所有会话操作加锁，消除 TOCTOU 错误
- 新增 insert_session_with_segments 原子性批量插入方法，解决会话持久化非原子问题
- 会话持久化改为单事务写入

#### 功能修复
- 实现 Ctrl+A 全选替换功能（之前文档宣称但未实现）
- 剪贴板回调增加黑名单检查（之前密码管理器中复制密码仍被记录）
- 修复 KeyboardHook char 解析运算符优先级隐患
- SessionManager 新增 MAX_SEGMENTS_PER_SESSION 限制，防止超长会话内存无限增长

#### UI/错误处理
- 后端控制方法（start/stop/pause/resume/toggle_privacy）统一加 try/except
- _tasks 字典读取后自动清理，防止内存单调增长
- web_ui.py os._exit 前加 0.5s 延迟确保 DB flush 完成
- AI 层降级链支持自定义提供商（不再仅限 FALLBACK_ORDER 硬编码列表）
- 版本号统一为 3.2.0（pyproject.toml 与 CHANGELOG 一致）
- 构建产物 title 修正为「职迹 WorkTrace」

### v3.1.0 (2026-07-03) — 职迹 WorkTrace：Web GUI + 品牌化 + 多模型

- 全新 Web GUI（pywebview + React）替代 tkinter，macOS 风格三栏
- 四视图导航（报告 / 统计 / 活动明细 / 设置）+ 全文搜索
- 常驻日历（圆角，撑满，双标记有采集 / 有日报，周月跳转）
- 设置页 API 配置可编辑表单 + 通用 OpenAI 兼容 Provider（智谱 / 阿里 / Kimi / DeepSeek / OpenAI / 自定义）+ 测试连接
- 隐私模式改真·开关（可随时关）
- 录制中生成日报 flush 修复
- 品牌化：改名「职迹 WorkTrace」，∞ 莫比乌斯环图标（圆角），Slogan，Local Only 标注
- 数据：5 库分叉合并为单一权威主库，历史库归档，清理冗余 188M

### v3.0 (2026-06-07) — Personal Recorder 升级模块

见 `CHANGELOG.md`。

### v2.3 (2026-05-27) — 周报 / 月报 + 目录整理 + 安全加固

- 周报与月报功能
- 目录整理与数据库合并
- 打包与安全加固
