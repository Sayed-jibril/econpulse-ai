import { useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ExternalLink, Search } from "lucide-react";
import { api } from "../api";
import type { AssetSummary, NewsResponse } from "../types";

interface NewsPageProps {
  asset: AssetSummary;
}

export function NewsPage({ asset }: NewsPageProps) {
  const [data, setData] = useState<NewsResponse | null>(null);
  const [selectedTypes, setSelectedTypes] = useState<string[]>([]);
  const [search, setSearch] = useState("");

  useEffect(() => {
    let active = true;
    api.getNews(asset.id).then((res) => {
      if (!active) return;
      setData(res);
      const types = Array.from(new Set(res.events.map((e) => e.event_type))).sort();
      setSelectedTypes(types);
    });
    return () => {
      active = false;
    };
  }, [asset.id]);

  const allTypes = useMemo(() => {
    if (!data) return [];
    return Array.from(new Set(data.events.map((e) => e.event_type))).sort();
  }, [data]);

  const filteredEvents = useMemo(() => {
    if (!data) return [];
    const q = search.trim().toLowerCase();
    return data.events.filter((ev) => {
      const typeOk = selectedTypes.length === 0 || selectedTypes.includes(ev.event_type);
      const qOk =
        !q ||
        ev.title.toLowerCase().includes(q) ||
        ev.summary.toLowerCase().includes(q) ||
        ev.source_name.toLowerCase().includes(q);
      return typeOk && qOk;
    });
  }, [data, selectedTypes, search]);

  const toggleType = (t: string) => {
    setSelectedTypes((prev) =>
      prev.includes(t) ? prev.filter((item) => item !== t) : [...prev, t]
    );
  };

  if (!data) {
    return (
      <div className="rounded-lg border border-slate-800 bg-[#0F172A]/85 p-6 text-xs text-slate-400">
        Loading news &amp; risk signals...
      </div>
    );
  }

  const avgDir = data.events.length
    ? data.events.reduce((acc, e) => acc + e.direction, 0) / data.events.length
    : 0;
  const dominantType = data.breakdown[0]?.event_type ?? "macro_neutral";

  return (
    <div className="space-y-5">
      {/* KPI Strip */}
      <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
        <div className="ep-card rounded-lg p-4">
          <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
            Scored Events
          </div>
          <div className="mt-2 font-mono-num text-2xl font-semibold text-slate-100">
            {data.events.length}
          </div>
        </div>
        <div className="ep-card rounded-lg p-4">
          <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
            Dominant Risk Category
          </div>
          <div className="mt-2 text-lg font-semibold capitalize text-sky-300">
            {dominantType.replace(/_/g, " ")}
          </div>
        </div>
        <div className="ep-card rounded-lg p-4">
          <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
            Avg Directional Impact
          </div>
          <div
            className={`mt-2 font-mono-num text-2xl font-semibold ${
              avgDir >= 0 ? "text-emerald-400" : "text-rose-400"
            }`}
          >
            {avgDir >= 0 ? "+" : ""}
            {avgDir.toFixed(2)}
          </div>
        </div>
        <div className="ep-card rounded-lg p-4">
          <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
            Regional Temp Anomaly
          </div>
          <div className="mt-2 font-mono-num text-2xl font-semibold text-slate-100">
            {data.weather_temp_anom >= 0 ? "+" : ""}
            {data.weather_temp_anom.toFixed(2)} °C
          </div>
        </div>
      </div>

      {/* Category Breakdown Chart */}
      {data.breakdown.length > 0 && (
        <div className="ep-card rounded-lg p-4 sm:p-5">
          <h3 className="text-sm font-semibold text-slate-100">
            Risk Category Breakdown &amp; Directional Bias
          </h3>
          <p className="mt-0.5 text-xs text-slate-400">
            Event volume by risk classification (green = net bullish, red = net bearish)
          </p>
          <div className="mt-3 h-[210px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={data.breakdown}
                layout="vertical"
                margin={{ top: 4, right: 32, left: 8, bottom: 4 }}
              >
                <CartesianGrid stroke="var(--ep-grid)" horizontal={false} />
                <XAxis
                  type="number"
                  tick={{ fill: "var(--ep-text-muted)", fontSize: 11 }}
                  axisLine={{ stroke: "var(--ep-grid)" }}
                  tickLine={false}
                />
                <YAxis
                  type="category"
                  dataKey="event_type"
                  width={135}
                  tick={{ fill: "var(--ep-text-secondary)", fontSize: 11.5 }}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip
                  cursor={{ fill: "rgba(14, 165, 233, 0.08)" }}
                  contentStyle={{
                    backgroundColor: "var(--ep-tooltip-bg)",
                    borderColor: "var(--ep-border-strong)",
                    color: "var(--ep-text)",
                    borderRadius: "8px",
                    fontSize: "12px",
                  }}
                  itemStyle={{ color: "var(--ep-text)" }}
                  labelStyle={{ color: "var(--ep-text-secondary)" }}
                />
                <Bar dataKey="count" radius={[4, 4, 4, 4]} name="Events">
                  {data.breakdown.map((b, i) => (
                    <Cell
                      key={i}
                      fill={b.avg_direction >= 0 ? "#10B981" : "#F43F5E"}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {/* Event Stream Table */}
      <div className="ep-card rounded-lg p-4 sm:p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            {allTypes.map((t) => {
              const active = selectedTypes.includes(t);
              return (
                <button
                  key={t}
                  type="button"
                  onClick={() => toggleType(t)}
                  className={`rounded-full border px-3 py-1 text-xs font-medium capitalize transition-colors ${
                    active
                      ? "border-sky-500/40 bg-sky-500/15 text-sky-300"
                      : "border-slate-700 bg-slate-800/50 text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {t.replace(/_/g, " ")}
                </button>
              );
            })}
          </div>

          <div className="relative w-full sm:w-64">
            <Search className="pointer-events-none absolute top-2.5 left-3 h-3.5 w-3.5 text-slate-500" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search headlines..."
              aria-label="Search headlines"
              className="ep-well ep-text w-full rounded-md py-1.5 pr-3 pl-8 text-xs placeholder-slate-500 focus:border-sky-500 focus:outline-none"
            />
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-[11px] uppercase tracking-wider text-slate-400">
                <th className="py-2 pr-3 font-medium">Published</th>
                <th className="py-2 pr-3 font-medium">Category</th>
                <th className="py-2 pr-3 text-right font-medium">Impact</th>
                <th className="py-2 pr-3 text-right font-medium">Conf.</th>
                <th className="py-2 pr-3 font-medium">Headline</th>
                <th className="py-2 text-right font-medium">Source</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {filteredEvents.map((ev, idx) => (
                <tr key={idx} className="ep-tr">
                  <td className="py-2.5 pr-3 font-mono-num whitespace-nowrap text-slate-400">
                    {ev.published_at.slice(0, 16).replace("T", " ")}
                  </td>
                  <td className="py-2.5 pr-3 whitespace-nowrap">
                    <span className="ep-badge-neutral rounded px-2 py-0.5 text-[11px] capitalize">
                      {ev.event_type.replace(/_/g, " ")}
                    </span>
                  </td>
                  <td className="py-2.5 pr-3 text-right font-mono-num whitespace-nowrap">
                    <span
                      className={`font-medium ${
                        ev.direction > 0.1
                          ? "text-emerald-400"
                          : ev.direction < -0.1
                            ? "text-rose-400"
                            : "text-slate-400"
                      }`}
                    >
                      {ev.direction >= 0 ? "+" : ""}
                      {ev.direction.toFixed(2)}
                    </span>
                  </td>
                  <td className="py-2.5 pr-3 text-right font-mono-num whitespace-nowrap text-slate-400">
                    {Math.round(ev.confidence * 100)}%
                  </td>
                  <td className="max-w-md py-2.5 pr-3 text-slate-200">{ev.title}</td>
                  <td className="py-2.5 text-right whitespace-nowrap">
                    <a
                      href={ev.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-sky-400 hover:text-sky-300"
                    >
                      <span>Open</span>
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  </td>
                </tr>
              ))}
              {filteredEvents.length === 0 && (
                <tr>
                  <td colSpan={6} className="py-6 text-center text-slate-500">
                    No matching news events found.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
