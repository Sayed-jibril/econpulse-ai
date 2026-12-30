import { useCallback, useEffect, useState } from "react";
import { Menu, Moon, Radio, RefreshCw, Sun, Zap } from "lucide-react";
import { api } from "./api";
import { BacktestQaPage } from "./components/BacktestQaPage";
import { MacroLabPage } from "./components/MacroLabPage";
import { NewsPage } from "./components/NewsPage";
import { OverviewPage } from "./components/OverviewPage";
import { Sidebar } from "./components/Sidebar";
import { SimulatorPage } from "./components/SimulatorPage";
import type {
  AssetSummary,
  LiveQuote,
  OverviewResponse,
  PageTab,
  PipelineInfo,
} from "./types";

export default function App() {
  const [assets, setAssets] = useState<AssetSummary[]>([]);
  const [pipelineInfo, setPipelineInfo] = useState<PipelineInfo | null>(null);
  const [selectedAssetId, setSelectedAssetId] = useState<string>("wti_crude");
  const [activeTab, setActiveTab] = useState<PageTab>("overview");
  const [overview, setOverview] = useState<OverviewResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [liveTicks, setLiveTicks] = useState<Record<string, LiveQuote>>({});
  const [liveEnabled, setLiveEnabled] = useState<boolean>(true);
  const [fetchingQuote, setFetchingQuote] = useState(false);
  const [syncingAsset, setSyncingAsset] = useState(false);
  const [syncingAll, setSyncingAll] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [theme, setTheme] = useState<"dark" | "light">(() => {
    const saved = localStorage.getItem("ep_theme");
    return saved === "light" ? "light" : "dark";
  });

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("ep_theme", theme);
  }, [theme]);

  const loadAssetsList = useCallback(async () => {
    const res = await api.getAssets();
    setAssets(res.assets);
    setPipelineInfo(res.latest_pipeline);
    if (res.assets.length > 0 && !res.assets.some((a) => a.id === selectedAssetId)) {
      setSelectedAssetId(res.assets[0].id);
    }
  }, [selectedAssetId]);

  const loadOverview = useCallback(async (assetId: string) => {
    try {
      setErrorMsg(null);
      const res = await api.getOverview(assetId);
      setOverview(res);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load market overview");
    }
  }, []);

  const refreshAllTicks = useCallback(async () => {
    setFetchingQuote(true);
    try {
      const res = await api.getLiveTicks();
      setLiveTicks(res.ticks);
    } finally {
      setFetchingQuote(false);
    }
  }, []);

  useEffect(() => {
    loadAssetsList();
  }, [loadAssetsList]);

  useEffect(() => {
    if (selectedAssetId) {
      loadOverview(selectedAssetId);
    }
  }, [selectedAssetId, loadOverview]);

  // Real-time auto-polling every 60s when live feed is active
  useEffect(() => {
    if (!liveEnabled) return;
    refreshAllTicks();
    const timer = window.setInterval(refreshAllTicks, 60000);
    return () => window.clearInterval(timer);
  }, [liveEnabled, refreshAllTicks]);

  const activeAsset =
    assets.find((a) => a.id === selectedAssetId) ?? overview?.asset ?? null;
  const activeTick = activeAsset ? liveTicks[activeAsset.id] : undefined;

  const handleSyncAsset = async () => {
    if (!activeAsset) return;
    setSyncingAsset(true);
    try {
      await api.syncAsset(activeAsset.id);
      await Promise.all([loadAssetsList(), loadOverview(activeAsset.id), refreshAllTicks()]);
    } finally {
      setSyncingAsset(false);
    }
  };

  const handleSyncAll = async () => {
    setSyncingAll(true);
    try {
      await api.syncAll();
      await Promise.all([
        loadAssetsList(),
        selectedAssetId ? loadOverview(selectedAssetId) : Promise.resolve(),
        refreshAllTicks(),
      ]);
    } finally {
      setSyncingAll(false);
    }
  };

  return (
    <div className="ep-bg ep-text flex h-screen w-screen overflow-hidden">
      <Sidebar
        assets={assets}
        liveTicks={liveTicks}
        selectedAssetId={selectedAssetId}
        onSelectAsset={setSelectedAssetId}
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        pipelineInfo={pipelineInfo}
        syncingAll={syncingAll}
        onSyncAll={handleSyncAll}
        mobileOpen={mobileNavOpen}
        onCloseMobile={() => setMobileNavOpen(false)}
      />

      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        {/* Crisp Single-Row Top Header */}
        <header
          className="ep-header flex h-14 shrink-0 items-center justify-between gap-2 border-b px-4 sm:px-6"
          style={{ borderColor: "var(--ep-border)" }}
        >
          <div className="flex min-w-0 items-center gap-2.5">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              aria-label="Open navigation menu"
              className="ep-btn-secondary rounded-md p-1.5 lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <h1 className="ep-text truncate text-sm font-semibold tracking-tight sm:text-[15px]">
              {activeAsset ? activeAsset.name : "Loading..."}
            </h1>
            {activeAsset && (
              <span className="ep-well shrink-0 rounded px-1.5 py-0.5 font-mono-num text-[11px] font-medium text-sky-500">
                {activeAsset.symbol}
              </span>
            )}
            {activeAsset && (
              <span className="ep-text-secondary hidden truncate text-xs xl:inline">
                {activeAsset.region} · {activeAsset.unit}
              </span>
            )}
          </div>

          <div className="flex shrink-0 items-center gap-2">
            {/* Live Quote Pill */}
            {activeTick && activeTick.price !== null && (
              <div className="hidden items-center gap-1.5 whitespace-nowrap rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 text-xs md:inline-flex">
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-500" />
                <span className="font-mono-num font-semibold text-emerald-500">
                  {activeTick.price.toFixed(2)}
                </span>
                <span className="font-mono-num text-[11px] text-emerald-500/80">
                  ({(activeTick.change_pct ?? 0) >= 0 ? "+" : ""}
                  {(activeTick.change_pct ?? 0).toFixed(2)}%)
                </span>
              </div>
            )}

            {/* Live Stream Toggle */}
            <button
              type="button"
              onClick={() => setLiveEnabled((v) => !v)}
              title="Toggle 60s real-time market feed"
              className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-md border px-2.5 py-1.5 text-xs font-medium transition-colors ${
                liveEnabled
                  ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-500"
                  : "ep-btn-secondary"
              }`}
            >
              <Radio className={`h-3.5 w-3.5 ${liveEnabled ? "animate-pulse" : ""}`} />
              <span className="hidden sm:inline">{liveEnabled ? "LIVE 60s" : "Paused"}</span>
            </button>

            {/* Manual Quote Refresh */}
            <button
              type="button"
              onClick={refreshAllTicks}
              disabled={fetchingQuote}
              aria-label="Refresh live quotes"
              className="ep-btn-secondary inline-flex items-center gap-1.5 whitespace-nowrap rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors disabled:opacity-50"
            >
              <Zap className={`h-3.5 w-3.5 text-sky-500 ${fetchingQuote ? "animate-pulse" : ""}`} />
              <span className="hidden sm:inline">
                {fetchingQuote ? "Updating..." : "Refresh Ticks"}
              </span>
            </button>

            {/* Dark / Light Mode Switch */}
            <button
              type="button"
              onClick={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
              aria-label="Toggle color theme"
              className="ep-btn-secondary inline-flex items-center justify-center rounded-md p-1.5 transition-colors"
            >
              {theme === "dark" ? (
                <Sun className="h-3.5 w-3.5 text-amber-400" />
              ) : (
                <Moon className="h-3.5 w-3.5 text-slate-700" />
              )}
            </button>

            {/* Sync Asset */}
            <button
              type="button"
              onClick={handleSyncAsset}
              disabled={syncingAsset || !activeAsset}
              className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-md bg-sky-500 px-3 py-1.5 text-xs font-semibold text-slate-950 transition-colors hover:bg-sky-400 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${syncingAsset ? "animate-spin" : ""}`} />
              <span className="hidden sm:inline">
                {syncingAsset ? "Syncing..." : "Sync Asset"}
              </span>
            </button>
          </div>
        </header>

        {/* Main Scrollable Canvas */}
        <main className="flex-1 overflow-y-auto p-4 sm:p-6">
          {errorMsg ? (
            <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-4 text-xs text-rose-400">
              Error loading data: {errorMsg}
            </div>
          ) : !overview || !activeAsset ? (
            <div className="ep-card rounded-lg p-6 text-xs ep-text-secondary">
              Loading market intelligence...
            </div>
          ) : activeTab === "overview" ? (
            <OverviewPage data={overview} />
          ) : activeTab === "simulator" ? (
            <SimulatorPage asset={activeAsset} />
          ) : activeTab === "macro" ? (
            <MacroLabPage asset={activeAsset} />
          ) : activeTab === "news" ? (
            <NewsPage asset={activeAsset} />
          ) : (
            <BacktestQaPage asset={activeAsset} />
          )}
        </main>
      </div>
    </div>
  );
}
