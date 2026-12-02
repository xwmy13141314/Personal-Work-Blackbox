import React, { useState, useEffect } from "react";
import { Camera, Images, RefreshCw, FolderOpen } from "lucide-react";
import { Empty } from "@/app/lib/utils";
import type { BlackboxApi, ScreenshotItem } from "@/lib/pywebview";

// ==================== 截图回看 ====================

export function ScreenshotsView({ api, date }: { api: BlackboxApi | null; date: string }) {
  const [items, setItems] = useState<ScreenshotItem[]>([]);
  const [selected, setSelected] = useState<ScreenshotItem | null>(null);
  const [loading, setLoading] = useState(false);
  const [allDates, setAllDates] = useState(false);
  const [message, setMessage] = useState("");

  const load = () => {
    if (!api) return;
    setLoading(true);
    api
      .list_screenshots(allDates ? "" : date)
      .then((d) => setItems(d.items || []))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, [api, date, allDates]);

  const capture = async () => {
    if (!api) return;
    setMessage("");
    try {
      const r = await api.capture_screenshot_now();
      setMessage(r.ok ? "已截图" : "未截图（可能处于隐私模式或暂不支持）");
      if (r.ok) load();
    } catch {
      setMessage("截图失败");
    }
  };

  return (
    <div className="flex-1 overflow-y-auto px-5 py-4 space-y-3">
      <div className="flex items-center gap-3 flex-wrap">
        <h1 className="text-[20px] font-semibold text-[var(--wt-text)] tracking-tight">截图回看</h1>
        <div className="flex gap-1 bg-black/[0.06] rounded-full p-0.5">
          <button
            onClick={() => setAllDates(false)}
            className={`px-3 py-0.5 rounded-full text-[11px] font-medium transition-all ${
              !allDates ? "bg-[var(--wt-accent)] text-white shadow-sm" : "text-[var(--wt-text-secondary)] hover:bg-black/[0.06]"
            }`}
          >
            今日
          </button>
          <button
            onClick={() => setAllDates(true)}
            className={`px-3 py-0.5 rounded-full text-[11px] font-medium transition-all ${
              allDates ? "bg-[var(--wt-accent)] text-white shadow-sm" : "text-[var(--wt-text-secondary)] hover:bg-black/[0.06]"
            }`}
          >
            全部
          </button>
        </div>
        <button
          onClick={load}
          title="刷新"
          className="ml-auto p-1.5 rounded-lg text-[var(--wt-text-secondary)] hover:bg-black/[0.06] transition-all"
        >
          <RefreshCw className="w-4 h-4" />
        </button>
        <button
          onClick={capture}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[var(--wt-accent)] text-white text-[11px] font-medium shadow-sm hover:opacity-90 transition-all"
        >
          <Camera className="w-3.5 h-3.5" />
          立即截图
        </button>
      </div>

      {message && <p className="text-[11px] text-[var(--wt-text-muted)]">{message}</p>}
      <p className="text-[11px] text-[var(--wt-text-muted)]">
        活动窗口定时截图 · 画面无变化不保存 · 隐私模式与聊天窗口自动跳过 · 共 {items.length} 张
      </p>

      {selected && (
        <div className="rounded-xl border border-[var(--wt-border)] bg-white p-3 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-[12px] font-semibold text-[var(--wt-text)]">
              {selected.date} {selected.time?.replace(/(\d{2})(\d{2})(\d{2})/, "$1:$2:$3")}
              {selected.isCad && (
                <span className="ml-2 px-1.5 py-0.5 rounded bg-orange-50 text-orange-600 text-[10px]">CAD</span>
              )}
            </span>
            <button
              onClick={() => setSelected(null)}
              className="text-[11px] text-[var(--wt-text-muted)] hover:text-[var(--wt-text)]"
            >
              收起
            </button>
          </div>
          {selected.thumb && (
            <img src={selected.thumb} alt="截图" className="max-w-full max-h-72 rounded-lg border border-[var(--wt-border)]" />
          )}
          {selected.summary && (
            <p className="text-[12px] text-[var(--wt-text)]">
              <span className="font-medium">概要：</span>{selected.summary}
            </p>
          )}
          {selected.text && (
            <pre className="text-[11px] text-[var(--wt-text-secondary)] whitespace-pre-wrap max-h-32 overflow-y-auto">
              {selected.text}
            </pre>
          )}
          <button
            onClick={async () => {
              setMessage("");
              try {
                const r = await api?.reveal_path(selected.path);
                if (r && !r.ok) setMessage(r.error || "打开失败");
              } catch {
                setMessage("打开失败");
              }
            }}
            className="flex items-center gap-1.5 text-[11px] text-[var(--wt-accent)] hover:underline"
          >
            <FolderOpen className="w-3.5 h-3.5" />
            在文件夹中显示
          </button>
        </div>
      )}

      <div className="rounded-xl border border-[var(--wt-border)] bg-white p-3">
        {loading ? (
          <p className="text-[12px] text-[var(--wt-text-muted)] py-8 text-center">加载中...</p>
        ) : items.length ? (
          <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-4 gap-2">
            {items.map((item, i) => (
              <button
                key={i}
                onClick={() => setSelected(item)}
                className={`text-left rounded-lg border p-1.5 transition-all hover:shadow-sm ${
                  selected?.path === item.path
                    ? "border-[var(--wt-accent)] bg-[var(--wt-accent)]/[0.04]"
                    : "border-[var(--wt-border)] hover:bg-black/[0.03]"
                }`}
              >
                {item.thumb ? (
                  <img src={item.thumb} alt={item.name} className="w-full h-24 object-cover rounded" />
                ) : (
                  <div className="w-full h-24 rounded bg-black/[0.04] flex items-center justify-center">
                    <Images className="w-5 h-5 text-[var(--wt-text-muted)]" />
                  </div>
                )}
                <div className="mt-1.5 text-[10px] text-[var(--wt-text)] truncate">
                  {item.date} {item.time?.slice(0, 4)}
                  {item.isCad ? " · CAD" : ""}
                </div>
                <div className="text-[10px] text-[var(--wt-text-muted)] truncate">
                  {item.summary || item.text?.slice(0, 30) || (item.icon ? `${item.icon} ${item.category}` : "") || item.process || ""}
                </div>
              </button>
            ))}
          </div>
        ) : (
          <Empty icon={Images} text="暂无截图，稍后可再回看" />
        )}
      </div>
    </div>
  );
}
