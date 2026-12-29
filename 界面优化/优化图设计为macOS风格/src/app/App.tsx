import { useEffect, useState } from "react";
import {
  Settings,
  ChevronRight,
  Activity,
  BarChart3,
  FileText,
  Search,
  Plus,
  Play,
  Pause,
  Square,
  Lock,
  RefreshCw,
  ChevronLeft,
  AlertTriangle,
  CheckCircle2,
  FileDown,
  Printer,
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Calendar } from "@/app/components/ui/calendar";
import {
  waitForApi,
  type BlackboxApi,
  type Status,
  type ApiConfig,
  type Report,
  type ReportType,
  type TaskStatus,
  type AppStats,
  type SessionItem,
  type SessionDetail,
  type SearchResult,
} from "@/lib/pywebview";
import logo from "@/assets/logo.png";

// 导入拆分后的组件和工具
import {
  type ViewKey,
  type ReportTabKey,
  navItems,
  REPORT_TABS,
  fmtDuration,
  weekRange,
  addDays,
  addMonths,
  parseDate,
  toDateStr,
  Badge,
  Empty,
} from "@/app/lib/utils";
import { Sidebar } from "@/app/components/Sidebar";
import { StatsView } from "@/app/components/StatsView";
import { ActivityView } from "@/app/components/ActivityView";
import { ScreenshotsView } from "@/app/components/ScreenshotsView";
import { SettingsView } from "@/app/components/SettingsView";
import { AboutView } from "@/app/components/AboutView";
import { TodoView } from "@/app/components/TodoView";
import { DashboardView } from "@/app/components/DashboardView";
import { QuickNoteView } from "@/app/components/QuickNoteView";
import { InsightsView } from "@/app/components/InsightsView";
import { GlobalSearchModal } from "@/app/components/GlobalSearchModal";

// ==================== 主应用 ====================

export default function App() {
  const [api, setApi] = useState<BlackboxApi | null>(null);
  const [status, setStatus] = useState<Status | null>(null);
  const [apiConfig, setApiConfig] = useState<ApiConfig | null>(null);
  const [reportType, setReportType] = useState<ReportType>("daily");
  const [reportTab, setReportTab] = useState<ReportTabKey>("daily");
  const [selectedDate, setSelectedDate] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [noteKeyword, setNoteKeyword] = useState("");
  const [dates, setDates] = useState<string[]>([]);
  const [reportedDates, setReportedDates] = useState<string[]>([]);
  const [report, setReport] = useState<Report | null>(null);
  const [reportLoading, setReportLoading] = useState(false);
  const [genState, setGenState] = useState<{ status: "idle" | "running" | "done" | "failed"; msg: string }>({
    status: "idle",
    msg: "",
  });
  const [exportNotice, setExportNotice] = useState<{ kind: "ok" | "err"; msg: string } | null>(null);
  const [chartSvg, setChartSvg] = useState("");
  const [chartState, setChartState] = useState<"idle" | "loading" | "done">("idle");

  // 导出报告为 HTML（后端渲染单文件，可离线/微信发送）
  const exportHtml = async () => {
    if (!api || !report) return;
    const r = await api.export_report("html", reportType, selectedDate);
    setExportNotice(r.ok ? { kind: "ok", msg: `已导出 HTML：${r.filename}` } : { kind: "err", msg: r.error || "导出失败" });
    setTimeout(() => setExportNotice(null), 4000);
  };

  // 导出 PDF：注入打印样式（仅报告正文可见）→ 浏览器/pywebview 打印 → 另存为 PDF
  const exportPdf = () => {
    if (!report) return;
    const style = document.createElement("style");
    style.id = "wt-print-report";
    style.textContent =
      "body *{visibility:hidden}.wt-print-area,.wt-print-area *{visibility:visible}.wt-print-area{position:absolute;left:0;top:0;width:100%;padding:32px;box-sizing:border-box}";
    document.head.appendChild(style);
    const cleanup = () => {
      style.remove();
      window.removeEventListener("afterprint", cleanup);
    };
    window.addEventListener("afterprint", cleanup);
    window.print();
    setTimeout(() => style.remove(), 2000); // 兜底：部分 webview 不触发 afterprint
  };

  // 分析时间分布（轮询任务，LLM 提取后返回环形图 SVG）
  const analyze = async () => {
    if (!api) return;
    setChartState("loading");
    setChartSvg("");
    try {
      const { task_id } = await api.analyze_report(reportType, selectedDate);
      const MAX_POLL = 60;
      const poll = async (attempt: number) => {
        if (attempt >= MAX_POLL) {
          setChartState("idle");
          return;
        }
        const t = await api.get_task_status(task_id);
        if (!t) {
          setChartState("idle");
          return;
        }
        if (t.status === "done") {
          const svg = t.result?.svg || "";
          if (svg) {
            setChartSvg(svg);
            setChartState("done");
          } else {
            setChartState("idle"); // 无时间分布数据，静默隐藏
          }
        } else if (t.status === "failed") {
          setChartState("idle"); // 失败静默降级，不报错
        } else {
          setTimeout(() => poll(attempt + 1), 1000);
        }
      };
      setTimeout(() => poll(1), 500);
    } catch {
      setChartState("idle");
    }
  };

  // 视图与搜索状态
  const [view, setView] = useState<ViewKey>("dashboard");
  const [search, setSearch] = useState("");

  // 初始化：等待桥接 + 拉取初始数据
  useEffect(() => {
    (async () => {
      const a = await waitForApi();
      setApi(a);
      const [s, c, ds, rd] = await Promise.all([
        a.get_status(),
        a.get_api_config(),
        a.get_available_dates(30),
        a.get_reported_dates(90),
      ]);
      setStatus(s);
      setApiConfig(c);
      setDates(ds);
      setReportedDates(rd);
      setSelectedDate(s.today);
    })();
  }, []);

  // 录制中每 5s 刷新状态
  useEffect(() => {
    if (!api || !status?.is_running) return;
    const id = setInterval(() => {
      api.get_status().then(setStatus).catch(() => {});
    }, 5000);
    return () => clearInterval(id);
  }, [api, status?.is_running]);

  // 切换报告类型/日期时加载报告
  useEffect(() => {
    if (!api || !selectedDate) return;
    let cancelled = false;
    (async () => {
      setReportLoading(true);
      setReport(null);
      setGenState({ status: "idle", msg: "" });
      const r = await api.get_report(reportType, selectedDate);
      if (!cancelled) {
        setReport(r);
        setReportLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [api, reportType, selectedDate]);

  // 报告加载成功后分析时间分布（generate 生成新报告后也会重跑）
  useEffect(() => {
    if (!api || !report?.markdown) {
      setChartState("idle");
      setChartSvg("");
      return;
    }
    analyze();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api, reportType, selectedDate, report?.markdown]);

  const refreshStatus = async () => {
    if (api) setStatus(await api.get_status());
  };

  const rec = {
    start: async () => {
      if (api) {
        try {
          await api.start_recording();
          await refreshStatus();
        } catch (e) {
          alert("启动录制失败：" + String(e));
          await refreshStatus();
        }
      }
    },
    stop: async () => {
      if (api) {
        try {
          await api.stop_recording();
          await refreshStatus();
        } catch (e) {
          alert("停止录制失败：" + String(e));
          await refreshStatus();
        }
      }
    },
    pause: async () => {
      if (api) {
        try {
          await api.pause_recording();
          await refreshStatus();
        } catch (e) {
          alert("暂停录制失败：" + String(e));
          await refreshStatus();
        }
      }
    },
    resume: async () => {
      if (api) {
        try {
          await api.resume_recording();
          await refreshStatus();
        } catch (e) {
          alert("恢复录制失败：" + String(e));
          await refreshStatus();
        }
      }
    },
    privacy: async () => {
      if (api) {
        try {
          await api.toggle_privacy();
          await refreshStatus();
        } catch (e) {
          alert("切换隐私模式失败：" + String(e));
          await refreshStatus();
        }
      }
    },
  };

  // 生成报告（轮询任务状态，最多轮询 120 次 = 2 分钟）
  const generate = async () => {
    if (!api) return;
    setGenState({ status: "running", msg: "生成中..." });
    try {
      const { task_id } = await api.generate_report(reportType, selectedDate);
      const MAX_POLL = 120; // 最大轮询次数（每次间隔 1s，共 2 分钟）
      const poll = async (attempt: number) => {
        if (attempt >= MAX_POLL) {
          setGenState({ status: "failed", msg: "生成超时：已等待超过 2 分钟仍未完成，请稍后重试或在「活动」中查看" });
          return;
        }
        const t: TaskStatus | null = await api.get_task_status(task_id);
        if (!t) {
          setGenState({ status: "failed", msg: "任务不存在" });
          return;
        }
        if (t.status === "done") {
          setGenState({ status: "done", msg: "生成成功" });
          setReport(await api.get_report(reportType, selectedDate));
          setReportedDates(await api.get_reported_dates(90));
          await refreshStatus();
        } else if (t.status === "failed") {
          setGenState({ status: "failed", msg: t.error || "生成失败" });
        } else {
          setTimeout(() => poll(attempt + 1), 1000);
        }
      };
      setTimeout(() => poll(1), 1000);
    } catch (e) {
      setGenState({ status: "failed", msg: String(e) });
    }
  };

  // 日期显示随报告类型变化：日=单日，周=周一~周日范围，月=yyyy-MM
  const dateLabel =
    reportType === "weekly"
      ? (() => {
          const [s, e] = weekRange(selectedDate);
          return `${s.slice(5)} ~ ${e.slice(5)}`;
        })()
      : reportType === "monthly"
      ? selectedDate.slice(0, 7)
      : selectedDate;

  const navDate = (dir: -1 | 1) => {
    if (reportType === "weekly") setSelectedDate(addDays(selectedDate, dir * 7));
    else if (reportType === "monthly") setSelectedDate(addMonths(selectedDate, dir));
    else {
      const idx = dates.indexOf(selectedDate);
      const ni = idx + dir;
      if (ni >= 0 && ni < dates.length) setSelectedDate(dates[ni]);
    }
  };
  const navDisabled = (dir: -1 | 1): boolean => {
    if (reportType !== "daily") return false;
    const idx = dates.indexOf(selectedDate);
    return dir === 1 ? idx >= dates.length - 1 : idx <= 0;
  };

  // 搜索：提交后跳到活动视图显示结果
  const submitSearch = () => {
    if (search.trim()) setView("activity");
  };
  const navigate = (k: ViewKey) => {
    setView(k);
    if (k !== "activity") setSearch("");
  };

  // Ctrl+K 全局搜索面板
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchOpen((v) => !v);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // 离开速记页时清空带入的关键字，避免下次进入残留过滤
  useEffect(() => {
    if (view !== "quicknote") setNoteKeyword("");
  }, [view]);

  // Ctrl+Alt+I 全局快捷键（v5.4）：后端唤起窗口并派发事件 → 跳转速记页
  // （输入框聚焦由 QuickNoteView 监听同一事件完成）
  useEffect(() => {
    const openNoteCapture = () => {
      setView("quicknote");
      setSearch("");
    };
    window.addEventListener("wt:open-note-capture", openNoteCapture);
    return () => window.removeEventListener("wt:open-note-capture", openNoteCapture);
  }, []);

  // 全局搜索面板：打开报告 / 跳转待办 / 跳转速记 / 搜输入记录
  const gsOpenReport = (type: string, date: string) => {
    if (type === "daily" || type === "weekly" || type === "monthly") {
      setReportType(type);
      setReportTab(type);
    }
    setSelectedDate(date);
    navigate("report");
  };
  const gsOpenNote = (kw: string) => {
    setNoteKeyword(kw);
    navigate("quicknote");
  };
  const gsSearchSegment = (text: string) => {
    setSearch(text);
    setView("activity");
  };

  const tabTitle = REPORT_TABS.find((t) => t.key === reportTab)?.title ?? "报告";
  const recBadge = (() => {
    if (!status) return { text: "加载中", variant: "default" as const };
    if (status.is_privacy) return { text: "隐私模式", variant: "yellow" as const };
    if (status.is_paused) return { text: "已暂停", variant: "yellow" as const };
    if (status.is_running) return { text: "运行中", variant: "green" as const };
    return { text: "未启动", variant: "default" as const };
  })();

  return (
    <div className="size-full flex flex-col bg-[var(--wt-bg)]">
      {/* 日历标记样式：有采集=蓝点，有日报=底色（选中日 day_selected 优先高亮） */}
      <style>{`
        .rdp-has-data{position:relative}
        .rdp-has-data::after{content:"";position:absolute;bottom:2px;left:50%;transform:translateX(-50%);width:4px;height:4px;border-radius:9999px;background:var(--wt-accent);pointer-events:none}
        .rdp-has-report:not(.day_selected){background:rgba(37,99,235,0.12);font-weight:600}
      `}</style>

      {/* 三栏布局直接铺满窗口（Windows 原生标题栏） */}
      <div className="flex flex-1 min-h-0">
        <Sidebar
          view={view}
          onNavigate={navigate}
          search={search}
          onSearchChange={setSearch}
          onSearchSubmit={submitSearch}
          onClearSearch={() => setSearch("")}
          status={status}
        />

        {/* ===== Main ===== */}
        <main className="flex-1 flex flex-col min-w-0 overflow-hidden bg-[var(--wt-bg)]">
          {view === "dashboard" && (
            <DashboardView api={api} onNavigate={navigate} />
          )}
          {view === "quicknote" && <QuickNoteView api={api} initialKeyword={noteKeyword} />}
          {view === "report" && (
            <>
              {/* Toolbar */}
              <div className="flex items-center gap-4 px-6 h-12 shrink-0 border-b border-[var(--wt-border)] bg-white">
                <div className="flex gap-0.5 bg-[var(--wt-bg)] rounded-md p-1">
                  {REPORT_TABS.map((t) => (
                    <button
                      key={t.key}
                      onClick={() => {
                        setReportTab(t.key);
                        if (t.key !== "insight") setReportType(t.key);
                      }}
                      className={`px-3 py-0.5 rounded text-[12px] font-medium transition-all ${
                        reportTab === t.key ? "bg-[var(--wt-accent)] text-white shadow-sm" : "text-[var(--wt-text-secondary)] hover:bg-black/[0.06]"
                      }`}
                    >
                      {t.label}
                    </button>
                  ))}
                </div>

                {reportTab !== "insight" && (
                <>
                <div className="flex items-center gap-1">
                  <button
                    onClick={() => navDate(1)}
                    disabled={navDisabled(1)}
                    className="w-6 h-6 flex items-center justify-center rounded hover:bg-black/[0.06] disabled:opacity-30 text-[var(--wt-text-tertiary)]"
                    title="上一个"
                  >
                    <ChevronLeft className="w-3.5 h-3.5" />
                  </button>

                  {/* 日期显示（日历常驻在右栏，这里只显示） */}
                  <span className="px-2 py-0.5 text-[12px] font-medium text-[var(--wt-text)] min-w-[110px] text-center select-none">
                    {dateLabel}
                  </span>

                  <button
                    onClick={() => navDate(-1)}
                    disabled={navDisabled(-1)}
                    className="w-6 h-6 flex items-center justify-center rounded hover:bg-black/[0.06] disabled:opacity-30 text-[var(--wt-text-tertiary)]"
                    title="下一个"
                  >
                    <ChevronLeft className="w-3.5 h-3.5 rotate-180" />
                  </button>
                </div>

                <div className="flex-1" />

                <button
                  onClick={exportHtml}
                  disabled={!report}
                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-[var(--wt-border)] bg-white text-[12px] font-medium text-[var(--wt-text)] hover:bg-[var(--wt-bg)] disabled:opacity-40 transition-all"
                  title="导出为 HTML 单文件（可离线 / 微信发送）"
                >
                  <FileDown className="w-3.5 h-3.5" />
                  HTML
                </button>
                <button
                  onClick={exportPdf}
                  disabled={!report}
                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-[var(--wt-border)] bg-white text-[12px] font-medium text-[var(--wt-text)] hover:bg-[var(--wt-bg)] disabled:opacity-40 transition-all"
                  title="打印 / 另存为 PDF"
                >
                  <Printer className="w-3.5 h-3.5" />
                  PDF
                </button>

                <button
                  onClick={generate}
                  disabled={genState.status === "running"}
                  className="flex items-center gap-1.5 px-4 py-1.5 rounded-md text-[12px] font-medium bg-[var(--wt-accent)] text-white hover:bg-[var(--wt-accent)]/90 disabled:opacity-60 transition-all"
                >
                  {genState.status === "running" ? (
                    <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                  ) : (
                    <Plus className="w-3.5 h-3.5" />
                  )}
                  {genState.status === "running" ? "生成中" : "生成报告"}
                </button>
                </>
                )}
                {reportTab === "insight" && (
                  <>
                    <div className="flex-1" />
                    <span className="text-[11px] text-[var(--wt-text-muted)]">
                      洞察基于本周与上周的采集数据自动生成
                    </span>
                  </>
                )}
              </div>

              {/* Body */}
              {reportTab === "insight" ? (
                <InsightsView api={api} />
              ) : (
              <div className="flex-1 overflow-y-auto px-5 py-4 space-y-3">
                <div>
                  <h1 className="text-[20px] font-semibold text-[var(--wt-text)] tracking-tight">
                    {tabTitle} · {dateLabel}
                  </h1>
                  <p className="text-[11px] text-[var(--wt-text-muted)] mt-0.5">
                    {report
                      ? `模型 ${report.model_used} · 生成于 ${report.generated_at.slice(0, 16).replace("T", " ")}`
                      : "暂无报告，点击「生成报告」"}
                  </p>
                </div>

                {genState.status === "failed" && (
                  <div className="flex items-start gap-2 rounded-xl border border-orange-200 bg-orange-50/70 p-3">
                    <AlertTriangle className="w-3.5 h-3.5 text-orange-500 mt-0.5 shrink-0" />
                    <p className="text-[11.5px] text-orange-700">{genState.msg}</p>
                  </div>
                )}
                {genState.status === "done" && (
                  <div className="flex items-center gap-2 rounded-xl border border-green-200 bg-green-50/70 p-3">
                    <CheckCircle2 className="w-3.5 h-3.5 text-green-600 shrink-0" />
                    <p className="text-[11.5px] text-green-700">报告已生成并保存</p>
                  </div>
                )}
                {exportNotice && (
                  <div className={`flex items-start gap-2 rounded-xl border p-3 ${exportNotice.kind === "ok" ? "border-green-200 bg-green-50/70" : "border-orange-200 bg-orange-50/70"}`}>
                    {exportNotice.kind === "ok" ? (
                      <CheckCircle2 className="w-3.5 h-3.5 text-green-600 shrink-0 mt-0.5" />
                    ) : (
                      <AlertTriangle className="w-3.5 h-3.5 text-orange-500 shrink-0 mt-0.5" />
                    )}
                    <p className={`text-[11.5px] ${exportNotice.kind === "ok" ? "text-green-700" : "text-orange-700"}`}>{exportNotice.msg}</p>
                  </div>
                )}

                <div className="wt-print-area rounded-xl border border-[var(--wt-border)] bg-white p-5 shadow-sm">
                  {reportLoading ? (
                    <p className="text-[12px] text-[var(--wt-text-muted)] py-8 text-center">加载中...</p>
                  ) : report?.markdown ? (
                    <>
                    <div
                      className="text-[12.5px] text-[var(--wt-text)] leading-relaxed
                        [&_h1]:text-[17px] [&_h1]:font-semibold [&_h1]:mt-1 [&_h1]:mb-2
                        [&_h2]:text-[14px] [&_h2]:font-semibold [&_h2]:mt-3 [&_h2]:mb-1.5
                        [&_h3]:text-[13px] [&_h3]:font-semibold [&_h3]:mt-2 [&_h3]:mb-1
                        [&_p]:my-1.5
                        [&_ul]:list-disc [&_ul]:pl-5 [&_ul]:my-1.5
                        [&_ol]:list-decimal [&_ol]:pl-5 [&_ol]:my-1.5
                        [&_li]:my-0.5
                        [&_strong]:font-semibold
                        [&_code]:bg-black/5 [&_code]:px-1 [&_code]:rounded [&_code]:text-[11.5px]
                        [&_pre]:bg-black/5 [&_pre]:p-2.5 [&_pre]:rounded-lg [&_pre]:my-2 [&_pre]:overflow-x-auto
                        [&_hr]:my-3 [&_hr]:border-black/10
                        [&_a]:text-[var(--wt-accent)] [&_a]:underline
                        [&_blockquote]:border-l-2 [&_blockquote]:border-black/15 [&_blockquote]:pl-3 [&_blockquote]:text-[var(--wt-text-tertiary)]"
                    >
                      <ReactMarkdown remarkPlugins={[remarkGfm]}>{report.markdown}</ReactMarkdown>
                    </div>
                    {chartState === "loading" && (
                      <div className="mt-4 pt-4 border-t border-black/10 flex items-center gap-2 text-[11.5px] text-[var(--wt-text-muted)]">
                        <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                        正在分析时间分布...
                      </div>
                    )}
                    {chartState === "done" && chartSvg && (
                      <div className="mt-4 pt-4 border-t border-black/10">
                        <p className="text-[12px] font-semibold text-[var(--wt-text)] mb-2 flex items-center gap-1.5">
                          <BarChart3 className="w-3.5 h-3.5 text-[var(--wt-accent)]" />
                          时间分布
                        </p>
                        <div dangerouslySetInnerHTML={{ __html: chartSvg }} className="max-w-[480px]" />
                      </div>
                    )}
                    </>
                  ) : (
                    <Empty icon={FileText} text={`该${tabTitle}暂无内容`} hint="点击右上角「生成报告」创建" />
                  )}
                </div>
              </div>
              )}
            </>
          )}

          {view === "stats" && <StatsView api={api} date={selectedDate || status?.today || ""} />}
          {view === "activity" && (
            <ActivityView
              api={api}
              date={selectedDate || status?.today || ""}
              search={search}
              onClearSearch={() => setSearch("")}
              onPickDate={(d) => {
                if (dates.indexOf(d) < 0) setDates((prev) => [d, ...prev]);
                setSelectedDate(d);
                setSearch("");
              }}
            />
          )}
          {view === "screenshots" && <ScreenshotsView api={api} date={selectedDate || status?.today || ""} />}
          {view === "todo" && (
            <TodoView
              api={api}
              date={selectedDate || status?.today || ""}
              onOpenReport={(rt, d) => {
                setReportType(rt)
                setSelectedDate(d)
                navigate("report")
              }}
            />
          )}
          {view === "settings" && <SettingsView api={api} apiConfig={apiConfig} />}
          {view === "about" && <AboutView />}
        </main>

        {/* ===== Right panel ===== */}
        <aside className="w-[320px] shrink-0 flex flex-col h-full overflow-y-auto border-l border-[var(--wt-border)] bg-[var(--wt-bg-sidebar)] px-4 py-4 space-y-4">
          {/* 录制状态 */}
          <div className="rounded-xl border border-[var(--wt-border)] bg-white p-4 shadow-sm">
            <div className="flex items-center justify-between mb-2">
              <p className="text-[11px] font-semibold text-[var(--wt-text)]">录制状态</p>
              <Badge variant={recBadge.variant}>{recBadge.text}</Badge>
            </div>
            <div className="space-y-1">
              <div className="flex items-center justify-between text-[10px] py-0.5">
                <span className="text-[var(--wt-text-muted)]">今日时长</span>
                <span className="text-[var(--wt-text)] font-medium">{status ? fmtDuration(status.elapsed_seconds) : "-"}</span>
              </div>
              <div className="flex items-center justify-between text-[10px] py-0.5" title="扣除空闲与采集中断后的实际活跃时长">
                <span className="text-[var(--wt-text-muted)]">有效活跃</span>
                <span className="text-[var(--wt-text)] font-medium">{status ? fmtDuration(status.active_seconds) : "-"}</span>
              </div>
              <div className="flex items-center justify-between text-[10px] py-0.5">
                <span className="text-[var(--wt-text-muted)]">片段数</span>
                <span className="text-[var(--wt-text)] font-medium">{status?.segment_count?.toLocaleString() ?? "-"}</span>
              </div>
              <div className="flex items-center justify-between text-[10px] py-0.5"
                   title={status?.process_started_at ? `今日首次采集；本次进程启动 ${status.process_started_at.slice(11, 16)}` : "今日首次采集时间"}>
                <span className="text-[var(--wt-text-muted)]">启动时间</span>
                <span className="text-[var(--wt-text)] font-medium">{status?.started_at ? status.started_at.slice(11, 16) : "--:--"}</span>
              </div>
            </div>

            <div className="mt-2.5 pt-2.5 border-t border-black/[0.06] space-y-1.5">
              {!status?.is_running ? (
                <button
                  onClick={rec.start}
                  className="w-full flex items-center justify-center gap-1.5 py-1.5 rounded-lg text-[11px] font-medium bg-[var(--wt-success)] text-white hover:brightness-110 transition-all"
                >
                  <Play className="w-3 h-3" />
                  启动录制
                </button>
              ) : status.is_paused ? (
                <div className="flex gap-1.5">
                  <button
                    onClick={rec.resume}
                    className="flex-1 flex items-center justify-center gap-1 py-1.5 rounded-lg text-[11px] font-medium bg-[var(--wt-success)] text-white hover:brightness-110 transition-all"
                  >
                    <Play className="w-3 h-3" /> 恢复
                  </button>
                  <button
                    onClick={rec.stop}
                    className="flex-1 flex items-center justify-center gap-1 py-1.5 rounded-lg text-[11px] font-medium bg-[var(--wt-danger)] text-white hover:brightness-110 transition-all"
                  >
                    <Square className="w-3 h-3" /> 停止
                  </button>
                </div>
              ) : (
                <div className="flex gap-1.5">
                  <button
                    onClick={rec.pause}
                    className="flex-1 flex items-center justify-center gap-1 py-1.5 rounded-lg text-[11px] font-medium bg-[var(--wt-warning)] text-white hover:brightness-110 transition-all"
                  >
                    <Pause className="w-3 h-3" /> 暂停
                  </button>
                  <button
                    onClick={rec.stop}
                    className="flex-1 flex items-center justify-center gap-1 py-1.5 rounded-lg text-[11px] font-medium bg-[var(--wt-danger)] text-white hover:brightness-110 transition-all"
                  >
                    <Square className="w-3 h-3" /> 停止
                  </button>
                </div>
              )}
              <button
                onClick={rec.privacy}
                className={`w-full flex items-center justify-center gap-1.5 py-1.5 rounded-lg text-[11px] font-medium transition-all ${
                  status?.is_privacy ? "bg-[var(--wt-warning)] text-white" : "bg-black/[0.06] text-[var(--wt-text-secondary)] hover:bg-black/[0.1]"
                }`}
              >
                <Lock className="w-3 h-3" />
                {status?.is_privacy ? "隐私模式开" : "隐私模式"}
              </button>
            </div>
          </div>

          {/* 提示卡 */}
          <div className="rounded-xl border border-[var(--wt-border)] bg-white p-4 shadow-sm">
            <div className="flex items-center gap-1.5 mb-1.5">
              <Activity className="w-3.5 h-3.5 text-[var(--wt-text-muted)]" />
              <p className="text-[11px] font-semibold text-[var(--wt-text)]">使用提示</p>
            </div>
            <p className="text-[10px] text-[var(--wt-text-muted)] leading-relaxed">
              右栏日历点选日期，蓝点=有采集、底色=有日报。周/月模式用左右箭头按周月切换。
            </p>
          </div>

          {/* 日历（常驻）：点选日期，标记有采集/有日报；纵向拉伸填满右栏 */}
          <div className="rounded-xl border border-[var(--wt-border)] bg-white overflow-hidden flex-1 flex flex-col shadow-sm">
            <Calendar
              mode="single"
              weekStartsOn={1}
              selected={selectedDate ? parseDate(selectedDate) : undefined}
              onSelect={(d) => {
                if (d) setSelectedDate(toDateStr(d));
              }}
              modifiers={{ hasData: dates.map(parseDate), hasReport: reportedDates.map(parseDate) }}
              modifiersClassNames={{ hasData: "rdp-has-data", hasReport: "rdp-has-report" }}
              className="flex-1 flex flex-col"
              classNames={{
                month: "flex flex-col gap-4 flex-1",
                table: "w-full border-collapse flex-1 flex flex-col",
                tbody: "flex-1 flex flex-col",
                row: "flex w-full mt-2 flex-1",
                head_cell: "text-[var(--wt-text-muted)] rounded-md flex-1 text-center font-normal text-[0.8rem]",
                day: "inline-flex items-center justify-center w-full h-full min-h-9 p-0 font-normal aria-selected:opacity-100 rounded-md bg-transparent hover:bg-black/[0.05] text-[var(--wt-text)]",
              }}
            />
            <div className="flex items-center justify-center gap-4 pb-2 text-[10px] text-[var(--wt-text-tertiary)]">
              <span className="flex items-center gap-1">
                <span className="w-2 h-2 rounded-full bg-[var(--wt-accent)]" />
                有采集
              </span>
              <span className="flex items-center gap-1">
                <span className="w-3 h-3 rounded-full" style={{ background: "rgba(37,99,235,0.12)" }} />
                有日报
              </span>
            </div>
          </div>
        </aside>
      </div>

      {/* 全局搜索面板（Ctrl+K） */}
      <GlobalSearchModal
        api={api}
        open={searchOpen}
        onClose={() => setSearchOpen(false)}
        onOpenReport={gsOpenReport}
        onNavigateTodo={() => navigate("todo")}
        onNavigateNote={gsOpenNote}
        onSearchSegment={gsSearchSegment}
      />
    </div>
  );
}
