import React, { useState, useEffect, useCallback, useRef } from "react";
import { Activity, Search, Languages, Sparkles } from "lucide-react";
import { fmtDuration, Empty } from "@/app/lib/utils";
import type { BlackboxApi, SessionItem, SessionDetail, SearchResult } from "@/lib/pywebview";

// ==================== 活动明细视图（含搜索结果） ====================

export function ActivityView({
  api,
  date,
  search,
  onClearSearch,
  onPickDate,
}: {
  api: BlackboxApi | null;
  date: string;
  search: string;
  onClearSearch: () => void;
  onPickDate: (d: string) => void;
}) {
  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [results, setResults] = useState<SearchResult[]>([]);
  const [expanded, setExpanded] = useState<number | null>(null);
  const [detail, setDetail] = useState<SessionDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [showPinyinConverted, setShowPinyinConverted] = useState(false);
  const [convertedSegments, setConvertedSegments] = useState<string[] | null>(null);
  const [convertedResults, setConvertedResults] = useState<Record<number, string>>({});
  // AI 增强转换状态（覆盖离线结果）
  const [aiState, setAiState] = useState<"idle" | "loading" | "done" | "error">("idle");
  const [aiError, setAiError] = useState<string | null>(null);
  const [aiSegments, setAiSegments] = useState<string[] | null>(null);
  const [aiResults, setAiResults] = useState<Record<number, string>>({});
  const aiPollRef = useRef(false);

  const q = search.trim();
  const mode: "search" | "list" = q ? "search" : "list";

  useEffect(() => {
    if (!api) return;
    setLoading(true);
    setExpanded(null);
    setDetail(null);
    const t = setTimeout(() => {
      if (q) {
        api.search_text(q).then((r) => {
          setResults(r.results);
          setLoading(false);
        });
      } else {
        api.get_sessions(date).then((s) => {
          setSessions(s);
          setLoading(false);
        });
      }
    }, 250);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api, date, q]);

  // 拼音转汉字：会话详情片段批量转换
  useEffect(() => {
    if (!api || !showPinyinConverted || !detail || !detail.segments.length) {
      setConvertedSegments(null);
      return;
    }
    let cancelled = false;
    const convertAll = async () => {
      const texts = await Promise.all(
        detail.segments.map((seg) =>
          seg.is_filtered
            ? seg.raw_text
            : api.convert_pinyin(seg.raw_text).then((r) => r.converted).catch(() => seg.raw_text)
        )
      );
      if (!cancelled) setConvertedSegments(texts);
    };
    convertAll();
    return () => { cancelled = true; };
  }, [api, showPinyinConverted, detail]);

  // 拼音转汉字：搜索结果批量转换
  useEffect(() => {
    if (!api || !showPinyinConverted || !results.length) {
      setConvertedResults({});
      return;
    }
    let cancelled = false;
    const convertAll = async () => {
      const entries = await Promise.all(
        results.map((r) =>
          r.is_filtered
            ? [r.id, r.text] as [number, string]
            : api.convert_pinyin(r.text).then((res) => [r.id, res.converted] as [number, string]).catch(() => [r.id, r.text] as [number, string])
        )
      );
      if (!cancelled) setConvertedResults(Object.fromEntries(entries));
    };
    convertAll();
    return () => { cancelled = true; };
  }, [api, showPinyinConverted, results]);

  // 切换识别开关 / 更换数据源时重置 AI 结果
  useEffect(() => {
    aiPollRef.current = false;
    setAiState("idle");
    setAiError(null);
    setAiSegments(null);
    setAiResults({});
  }, [showPinyinConverted, detail, results]);

  // AI 增强转换：当前可见文本批量一次 LLM 调用，轮询任务结果
  const runAiConvert = useCallback(async () => {
    if (!api || aiState === "loading") return;
    const texts = mode === "search"
      ? results.map((r) => (r.is_filtered ? "" : r.text))
      : detail?.segments.map((seg) => (seg.is_filtered ? "" : seg.raw_text)) ?? [];
    if (!texts.length) return;

    setAiState("loading");
    setAiError(null);
    try {
      const { task_id, error } = await api.convert_pinyin_ai(texts);
      if (!task_id) {
        setAiState("error");
        setAiError(error || "AI 层未初始化");
        return;
      }
      aiPollRef.current = true;
      const MAX_POLL = 90;
      const poll = async (attempt: number) => {
        if (!aiPollRef.current) return;
        if (attempt >= MAX_POLL) {
          setAiState("error");
          setAiError("AI 转换超时");
          return;
        }
        const t = await api.get_task_status(task_id);
        if (!aiPollRef.current) return;
        if (!t) {
          setAiState("error");
          setAiError("任务已失效");
          return;
        }
        if (t.status === "done") {
          const aiTexts: string[] = t.result?.texts ?? [];
          if (aiTexts.length === texts.length) {
            if (mode === "search") {
              const map: Record<number, string> = {};
              results.forEach((r, i) => { map[r.id] = aiTexts[i] ?? r.text; });
              setAiResults(map);
            } else {
              setAiSegments(aiTexts);
            }
            setAiState("done");
          } else {
            setAiState("error");
            setAiError("AI 输出数量不匹配");
          }
        } else if (t.status === "failed") {
          setAiState("error");
          setAiError(t.error || "AI 转换失败");
        } else {
          setTimeout(() => poll(attempt + 1), 1000);
        }
      };
      setTimeout(() => poll(1), 500);
    } catch {
      setAiState("error");
      setAiError("AI 调用异常");
    }
  }, [api, aiState, mode, results, detail]);

  const openDetail = async (id: number) => {
    if (!api) return;
    if (expanded === id) {
      setExpanded(null);
      return;
    }
    setExpanded(id);
    setDetail(null);
    const d = await api.get_session_detail(id);
    setDetail(d);
  };

  return (
    <div className="flex-1 overflow-y-auto px-5 py-4 space-y-3">
      <div className="flex items-center gap-2 flex-wrap">
        <h1 className="text-[20px] font-semibold text-[var(--wt-text)] tracking-tight">
          {mode === "search" ? `搜索“${q}”` : `活动明细 · ${date}`}
        </h1>
        {mode === "search" && (
          <button onClick={onClearSearch} className="text-[11px] text-[var(--wt-accent)] hover:underline">
            清除搜索
          </button>
        )}
        <button
          onClick={() => setShowPinyinConverted(!showPinyinConverted)}
          className={`text-[11px] px-2 py-0.5 rounded-full transition-all ${
            showPinyinConverted ? "bg-[var(--wt-accent)] text-white" : "text-[var(--wt-text-muted)] hover:bg-black/[0.06]"
          }`}
          title="切换拼音/汉字显示"
        >
          <Languages className="w-3 h-3 inline mr-1" />
          {showPinyinConverted ? "智能识别" : "原文"}
        </button>
        {showPinyinConverted && (
          <button
            onClick={runAiConvert}
            disabled={aiState === "loading" || !(mode === "search" ? results.length : detail?.segments.length)}
            className={`text-[11px] px-2 py-0.5 rounded-full transition-all disabled:opacity-40 ${
              aiState === "done"
                ? "bg-[var(--wt-accent)]/15 text-[var(--wt-accent)]"
                : "text-[var(--wt-text-muted)] hover:bg-black/[0.06]"
            }`}
            title="用大模型重新识别拼音（需配置 API Key，效果更准）"
          >
            <Sparkles className="w-3 h-3 inline mr-1" />
            {aiState === "loading" ? "AI 识别中..." : aiState === "done" ? "AI 已增强" : "AI 增强"}
          </button>
        )}
        {showPinyinConverted && aiState === "error" && aiError && (
          <span className="text-[10px] text-[var(--wt-text-muted)]" title={aiError}>
            {aiError}
          </span>
        )}
      </div>

      <div className="space-y-2">
        {loading ? (
          <p className="text-[12px] text-[var(--wt-text-muted)] py-8 text-center">加载中...</p>
        ) : mode === "search" ? (
          results.length ? (
            results.map((r) => (
              <div key={r.id} className="rounded-xl border border-black/10 bg-white/70 p-3">
                <div className="flex justify-between text-[10px] text-[var(--wt-text-muted)]">
                  <button onClick={() => onPickDate(r.date)} className="text-[var(--wt-accent)] hover:underline">
                    {r.date}
                  </button>
                  <span>
                    {r.icon ? `${r.icon} ` : ""}{r.category || r.process_name || "未知应用"} · {r.source === "clipboard" ? "剪贴板" : "输入"}
                  </span>
                </div>
                <p className="text-[12px] mt-1 text-[var(--wt-text)] line-clamp-2 break-all">
                  {r.is_filtered
                    ? "（已隐私过滤）"
                    : showPinyinConverted
                      ? (() => {
                          const ai = aiResults[r.id];
                          const conv = convertedResults[r.id];
                          const shown = ai ?? conv ?? r.text;
                          return (
                            <>
                              {ai !== undefined && <Sparkles className="w-3 h-3 inline mr-1 text-[var(--wt-accent)]" />}
                              <span className={ai !== undefined ? "text-[var(--wt-accent)]" : undefined}>{shown}</span>
                            </>
                          );
                        })()
                      : r.text}
                </p>
                {r.window_title && <p className="text-[10px] text-[var(--wt-text-faint)] truncate mt-0.5">{r.window_title}</p>}
              </div>
            ))
          ) : (
            <Empty icon={Search} text={`未找到“${q}”相关记录`} hint="试试其他关键词，或清除搜索查看当日活动" />
          )
        ) : sessions.length ? (
          sessions.map((s) => (
            <div key={s.id} className="rounded-xl border border-black/10 bg-white/70 overflow-hidden">
              <button onClick={() => openDetail(s.id)} className="w-full flex items-center justify-between p-3 text-left hover:bg-black/[0.02]">
                <div className="min-w-0">
                  <p className="text-[12px] font-medium text-[var(--wt-text)] truncate flex items-center gap-1.5">
                    {s.icon ? `${s.icon} ` : ""}{s.category || s.process_name || "未知应用"}
                    {s.segment_count != null && s.segment_count > 0 && (
                      <span className="inline-block text-[9px] bg-[var(--wt-accent)] text-white px-1.5 py-0.5 rounded-full leading-none">
                        {s.segment_count} 条输入
                      </span>
                    )}
                  </p>
                  <p className="text-[10px] text-[var(--wt-text-muted)] truncate">{s.window_title || "（无窗口标题）"}</p>
                  {s.process_name && s.category && (
                    <p className="text-[9px] text-[var(--wt-text-faint)] truncate">{s.process_name}</p>
                  )}
                </div>
                <div className="text-right shrink-0 ml-2">
                  <p className="text-[11px] font-medium text-[var(--wt-text)]">{fmtDuration(s.active_seconds)}</p>
                  <p className="text-[10px] text-[var(--wt-text-muted)]">{s.start_time.slice(11, 16)}</p>
                </div>
              </button>
              {expanded === s.id && (
                <div className="px-3 pb-3 pt-2 border-t border-black/[0.06] space-y-1 max-h-52 overflow-y-auto">
                  {detail === null ? (
                    <p className="text-[11px] text-[var(--wt-text-muted)]">加载中...</p>
                  ) : detail.segments.length ? (
                    detail.segments.map((seg, i) => (
                      <p key={i} className="text-[11px] text-[var(--wt-text-secondary)] break-all">
                        <span className="text-[var(--wt-text-muted)] mr-1">{seg.timestamp.slice(11, 16)}</span>
                        {seg.is_filtered
                          ? "（已隐私过滤）"
                          : showPinyinConverted
                            ? (() => {
                                const ai = aiSegments?.[i];
                                const conv = convertedSegments?.[i];
                                const shown = ai ?? conv ?? seg.raw_text;
                                return (
                                  <>
                                    {ai !== undefined && <Sparkles className="w-3 h-3 inline mr-1 text-[var(--wt-accent)]" />}
                                    <span className={ai !== undefined ? "text-[var(--wt-accent)]" : undefined}>{shown}</span>
                                  </>
                                );
                              })()
                            : seg.raw_text}
                      </p>
                    ))
                  ) : (
                    <p className="text-[11px] text-[var(--wt-text-muted)]">该应用期间无文本输入记录（仅有窗口活动时长）。可能原因：未按回车/Tab提交、输入被隐私过滤、或在此窗口中仅浏览未输入。</p>
                  )}
                </div>
              )}
            </div>
          ))
        ) : (
          <Empty icon={Activity} text={`${date} 无会话记录`} hint="启动录制后，这里会展示各应用的输入明细" />
        )}
      </div>
    </div>
  );
}
