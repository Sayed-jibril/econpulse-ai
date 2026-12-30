import {
  Activity,
  BarChart3,
  Globe2,
  Newspaper,
  RefreshCw,
  SlidersHorizontal,
  X,
} from "lucide-react";
import type { AssetSummary, LiveQuote, PageTab, PipelineInfo } from "../types";

interface SidebarProps {
  assets: AssetSummary[];
  liveTicks: Record<string, LiveQuote>;
  selectedAssetId: string;
  onSelectAsset: (id: string) => void;
  activeTab: PageTab;
  onSelectTab: (tab: PageTab) => void;
  pipelineInfo: PipelineInfo | null;
  syncingAll: boolean;
  onSyncAll: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

const NAV_ITEMS: { id: PageTab; label: string; icon: typeof Activity }[] = [
  { id: "overview", label: "Market Overview", icon: Activity },
  { id: "simulator", label: "Shock Simulator", icon: SlidersHorizontal },
  { id: "macro", label: "Cross-Asset Macro Lab", icon: Globe2 },
  { id: "news", label: "News & Risk Signals", icon: Newspaper },
  { id: "backtest", label: "Validation & Q&A", icon: BarChart3 },
];

export function Sidebar({
  assets,
  liveTicks,
  selectedAssetId,
  onSelectAsset,
  activeTab,
  onSelectTab,
  pipelineInfo,
  syncingAll,
  onSyncAll,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  const railContent = (
    <div className="ep-rail flex h-full w-[256px] flex-col border-r">
      {/* Brand Header */}
      <div
        className="flex h-14 shrink-0 items-center justify-between border-b px-4"
        style={{ borderColor: "var(--ep-border)" }}
      >
        <div className="flex items-center gap-2.5">
          <div className="flex h-7 w-7 items-center justify-center rounded-md border border-sky-500/30 bg-sky-500/10">
            <svg
              viewBox="0 0 24 24"
              className="h-3.5 w-3.5 text-sky-500"
              fill="none"
              stroke="currentColor"
              strokeWidth="2.2"
            >
              <path d="M3 16l5-5 4 3 9-9" strokeLinecap="round" strokeLinejoin="round" />
              <path d="M17 5h4v4" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </div>
          <div>
            <div className="ep-text text-[13.5px] font-semibold tracking-tight">
              EconPulse AI
            </div>
            <div className="ep-text-muted text-[10.5px] font-medium">
              Macro &amp; Shock Terminal
            </div>
          </div>
        </div>
        <button
          type="button"
          onClick={onCloseMobile}
          aria-label="Close navigation"
          className="ep-text-secondary rounded p-1 hover:bg-sky-500/10 lg:hidden"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Navigation */}
      <div className="px-3 pt-4">
        <div className="ep-text-muted mb-1.5 px-2 text-[10px] font-semibold uppercase tracking-wider">
          Workspace
        </div>
        <nav className="space-y-0.5">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  onSelectTab(item.id);
                  onCloseMobile();
                }}
                className={`flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-left text-[12.5px] font-medium transition-colors ${
                  active
                    ? "bg-sky-500/15 text-sky-500 ring-1 ring-inset ring-sky-500/30"
                    : "ep-text-secondary hover:bg-sky-500/8"
                }`}
              >
                <Icon className={`h-4 w-4 shrink-0 ${active ? "text-sky-500" : "ep-text-muted"}`} />
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
        </nav>
      </div>

      {/* Instrument Watchlist */}
      <div className="mt-5 flex-1 overflow-y-auto px-3 pb-3">
        <div className="ep-text-muted mb-1.5 px-2 text-[10px] font-semibold uppercase tracking-wider">
          Tracked Instruments
        </div>
        <div className="space-y-0.5">
          {assets.map((asset) => {
            const selected = asset.id === selectedAssetId;
            const tick = liveTicks[asset.id];
            const displayPrice =
              tick && tick.price !== null ? tick.price : asset.latest_price;
            const displayChg =
              tick && tick.change_pct !== null ? tick.change_pct : asset.change_1w_pct;
            const pos = displayChg >= 0;

            return (
              <button
                key={asset.id}
                type="button"
                onClick={() => {
                  onSelectAsset(asset.id);
                  onCloseMobile();
                }}
                className={`flex w-full items-center justify-between rounded-md px-2.5 py-2 text-left transition-colors ${
                  selected
                    ? "bg-sky-500/10 ring-1 ring-inset ring-sky-500/25"
                    : "hover:bg-sky-500/5"
                }`}
              >
                <div className="min-w-0 pr-2">
                  <div
                    className={`truncate text-[12px] font-medium ${
                      selected ? "ep-text font-semibold" : "ep-text-secondary"
                    }`}
                  >
                    {asset.name}
                  </div>
                  <div className="ep-text-muted font-mono-num text-[10.5px]">
                    {asset.symbol} · {asset.category}
                  </div>
                </div>
                <div className="shrink-0 text-right">
                  <div className="ep-text font-mono-num text-[12px] font-medium">
                    {displayPrice !== null
                      ? displayPrice.toLocaleString(undefined, {
                          minimumFractionDigits: 2,
                          maximumFractionDigits: 2,
                        })
                      : "—"}
                  </div>
                  <div
                    className={`font-mono-num text-[10.5px] font-medium ${
                      pos ? "text-emerald-500" : "text-rose-500"
                    }`}
                  >
                    {displayChg >= 0 ? "+" : ""}
                    {displayChg.toFixed(2)}%
                  </div>
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {/* Pipeline Status Footer */}
      <div
        className="ep-well border-t p-3"
        style={{ borderColor: "var(--ep-border)" }}
      >
        <div className="mb-1.5 flex items-center justify-between text-[11px]">
          <span className="ep-text-secondary flex items-center gap-1.5">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
            Pipeline Ready
          </span>
          <span className="ep-text-muted font-mono-num text-[10.5px]">
            {pipelineInfo ? pipelineInfo.llm_provider : "local"}
          </span>
        </div>
        {pipelineInfo && (
          <div className="ep-text-muted mb-2.5 font-mono-num text-[10.5px]">
            Sync: {pipelineInfo.started_at.slice(0, 16).replace("T", " ")} UTC
          </div>
        )}
        <button
          type="button"
          onClick={onSyncAll}
          disabled={syncingAll}
          className="ep-btn-secondary flex w-full items-center justify-center gap-1.5 rounded-md px-3 py-1.5 text-[12px] font-medium transition-colors disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${syncingAll ? "animate-spin" : ""}`} />
          <span>{syncingAll ? "Syncing All..." : "Sync All Instruments"}</span>
        </button>
      </div>
    </div>
  );

  return (
    <>
      <aside className="hidden h-screen shrink-0 lg:block">{railContent}</aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/60 backdrop-blur-xs"
            onClick={onCloseMobile}
          />
          <div className="relative z-10 h-full">{railContent}</div>
        </div>
      )}
    </>
  );
}
